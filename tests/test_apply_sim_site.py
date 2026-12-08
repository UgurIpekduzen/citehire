"""The job-site features of the simulation: facts, filters, kept lists."""

import re
from pathlib import Path

import pytest

from apply_sim import facts, pages, texts
from tests.test_apply_sim import Site

ROOT = Path(__file__).resolve().parent.parent
SCRIPT = ROOT / "apply_sim" / "static" / "apply.js"


@pytest.fixture
def site():
    """A site over a fake API holding one approved and one draft posting."""
    found = Site()
    yield found
    found.store.close()


def test_the_facts_of_a_posting_are_always_the_same() -> None:
    assert facts.facts_of("P-1", "text") == facts.facts_of("P-1", "text")
    other = {facts.facts_of(f"P-{n}").company for n in range(30)}
    assert len(other) > 1


def test_the_facts_come_from_the_lists_of_the_module() -> None:
    for number in range(40):
        one = facts.facts_of(f"P-{number}")
        assert one.company in facts.COMPANIES and one.city in facts.CITIES
        assert one.work in facts.WORK_KINDS and one.level in facts.LEVELS
        assert 1 <= one.days_ago <= facts.MAX_DAYS_AGO


@pytest.mark.parametrize(
    ("text", "level"),
    [
        ("At least 1 year in an analyst role, 1 years", "junior"),
        ("Required: 3+ years of Python", "mid"),
        ("En az 6 yıl deneyim", "senior"),
    ],
)
def test_the_level_is_read_from_the_years(text, level) -> None:
    assert facts.facts_of("P-1", text).level == level


def test_work_tied_to_a_place_is_never_remote() -> None:
    """A warehouse job is shown as on site whatever its id picks."""
    for number in range(30):
        one = facts.facts_of(f"P-{number}", "Evening shift of our warehouse")
        assert one.work == "office"
    assert len({facts.facts_of(f"P-{n}").work for n in range(30)}) > 1


def test_a_company_slug_is_plain_and_stable() -> None:
    assert facts.slug_of("Çözüm Ağacı Ltd.") == "cozum-agaci-ltd"
    assert facts.slug_of("Kuzey Teknoloji") == "kuzey-teknoloji"


def test_the_list_carries_facts_filters_and_a_count(site) -> None:
    page = site.http.get("/?lang=en").text
    for key in ("filter-work", "filter-city", "filter-level", 'id="sort"'):
        assert key in page
    assert "1 jobs found" in page and "data-save" in page
    assert 'href="/saved"' in page and 'href="/applications"' in page
    one = facts.facts_of("P-1", "")
    assert one.company in page and f'data-where="{one.city}"' in page


def test_a_draft_has_no_card_and_no_company_page(site) -> None:
    slug = facts.facts_of("P-2", "A draft").slug
    assert "A draft" not in site.http.get("/").text
    assert "A draft" not in site.http.get(f"/companies/{slug}").text


def test_a_company_page_lists_its_open_postings(site) -> None:
    slug = facts.facts_of("P-1", "").slug
    page = site.http.get(f"/companies/{slug}")
    assert page.status_code == 200 and "Backend Developer" in page.text
    assert site.http.get("/companies/no-such").status_code == 404


def test_a_company_slug_with_odd_characters_is_not_found(site) -> None:
    for slug in ("%3Cscript%3E", "..%2F..", "x" * 300):
        assert site.http.get(f"/companies/{slug}").status_code == 404


def test_a_posting_page_has_save_share_and_chips(site) -> None:
    page = site.http.get("/jobs/P-1?lang=en").text
    assert 'id="share"' in page and "data-save" in page
    assert 'id="posting" data-id="P-1"' in page
    assert "data-applied-chip" in page and 'id="applied-note"' in page


def test_similar_postings_never_list_the_posting_itself(site) -> None:
    page = site.http.get("/jobs/P-1").text
    assert page.count('data-id="P-1"') == 1


@pytest.mark.parametrize("path", ["/saved", "/applications"])
def test_the_kept_pages_hold_only_a_skeleton(site, path) -> None:
    """The lists live in the browser: the server writes none of them."""
    reply = site.http.get(path)
    assert reply.status_code == 200
    assert 'id="skeleton"' in reply.text and 'id="stored-list"' in reply.text
    assert "Backend Developer" not in reply.text


def test_the_new_pages_ask_the_api_nothing_new(site) -> None:
    for path in ("/", "/saved", "/applications", "/jobs/P-1"):
        site.http.get(path)
    assert {m for m, _ in site.api.requests} == {"GET"}
    assert all(p.startswith("/postings") for _, p in site.api.requests)
    assert site.api.credentials == []


def test_the_new_pages_keep_the_strict_policy(site) -> None:
    for path in ("/", "/saved", "/applications", "/jobs/P-1"):
        reply = site.http.get(path)
        assert "unsafe-inline" not in reply.headers["content-security-policy"]
        assert "<script>" not in reply.text.replace('type="application', "")


def test_every_text_the_script_reads_exists() -> None:
    used = set(re.findall(r"MESSAGES\.(js_\w+)", SCRIPT.read_text("utf-8")))
    for lang in texts.LANGS:
        assert used <= set(texts.TEXTS[lang]), used - set(texts.TEXTS[lang])


def test_a_day_ago_is_not_written_as_one_days() -> None:
    assert pages.posted_text("en", 1) == "Yesterday"
    assert pages.posted_text("en", 3) == "3 days ago"
    assert pages.posted_text("tr", 3) == "3 gün önce"


def test_the_script_keeps_nothing_on_the_server() -> None:
    code = SCRIPT.read_text("utf-8")
    assert "localStorage" in code
    assert "fetch(" in code and code.count("fetch(") == 1


def test_the_list_has_a_page_size_and_a_pager(site) -> None:
    page = site.http.get("/?lang=en").text
    assert f'data-per-page="{pages.JOBS_PER_PAGE}"' in page
    assert 'id="pager"' in page and 'aria-label="Pages"' in page


def test_the_page_size_is_a_whole_number_above_zero() -> None:
    assert isinstance(pages.JOBS_PER_PAGE, int) and pages.JOBS_PER_PAGE > 0


def test_a_row_layout_keeps_the_hidden_rule_working() -> None:
    """A rule that sets `display` on a row must not show a hidden one."""
    css = (ROOT / "apply_sim" / "static" / "style.css").read_text("utf-8")
    assert ".jobs:not(.mini) .job[hidden]" in css
