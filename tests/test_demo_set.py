"""The demo scenario stays well formed and free of real people.

The expected statuses are the author's; here only the shape is checked
(five statuses for each judged candidate, known keys, a repeated CV that
names an existing candidate) and that the identity lines are generated and
the same on every run.
"""

import pytest

from eval import demo, demo_set
from src.guardrails import protected
from src.identity import detect, posting_scan, scan

KEYS = [c.key for c in demo_set.CANDIDATES]
REQUIREMENTS = {p.key: p.requirements for p in demo_set.POSTINGS}


def test_every_candidate_has_a_posting_and_a_unique_key() -> None:
    assert len(set(KEYS)) == len(KEYS)
    assert {c.posting for c in demo_set.CANDIDATES} <= set(REQUIREMENTS)


def test_expected_statuses_match_the_requirements() -> None:
    for c in demo_set.CANDIDATES:
        if c.expected:
            assert len(c.expected) == len(REQUIREMENTS[c.posting])
            assert set(c.expected) <= {*demo_set.STATUSES}


def test_a_repeat_and_an_order_name_real_candidates() -> None:
    for c in demo_set.CANDIDATES:
        assert not c.duplicate_of or c.duplicate_of in KEYS
        assert set(c.below) <= set(KEYS)


def test_the_quotes_are_in_the_posting() -> None:
    for p in (*demo_set.POSTINGS, *demo_set.SITE_POSTINGS):
        for _, _, _, quote in p.requirements:
            assert quote in p.text


def test_site_postings_have_keys_of_their_own() -> None:
    """A shared key would make the seed skip one of the two postings."""
    postings = (*demo_set.POSTINGS, *demo_set.SITE_POSTINGS)
    assert len({p.key for p in postings}) == len(postings)
    assert len({p.text for p in postings}) == len(postings)


@pytest.mark.parametrize(
    "posting", demo_set.SITE_POSTINGS, ids=lambda p: p.key
)
def test_a_site_posting_asks_nothing_protected(posting) -> None:
    """No requirement of a sample posting is one the application refuses."""
    for skill, _, _, quote in posting.requirements:
        assert not protected.protected_categories(f"{skill}. {quote}")
    assert not posting_scan.scan_posting(posting.text)


def test_identity_is_the_same_on_every_run() -> None:
    assert demo.identity("D01") == demo.identity("D01")
    assert demo.identity("D01") != demo.identity("D02")


def test_the_identity_lines_are_separated() -> None:
    for c in demo_set.CANDIDATES:
        text = demo.cv_text(c)
        values = demo.identity(c.key)
        content = detect.separate(text).content
        for field in ("name", "email", "phone"):
            assert values[field] not in content
        assert scan.scan(content) == set() or c.key == "D10"


def test_accepted_differences_name_real_cells() -> None:
    cells = {
        (c.key, req[0])
        for c in demo_set.CANDIDATES
        if c.expected
        for req in REQUIREMENTS[c.posting]
    }
    assert set(demo_set.ACCEPTED_CELLS) <= cells


def test_an_accepted_status_is_not_the_expected_one() -> None:
    """Else the entry accepts nothing."""
    expected = {
        (c.key, req[0]): want
        for c in demo_set.CANDIDATES
        if c.expected
        for req, want in zip(REQUIREMENTS[c.posting], c.expected, strict=True)
    }
    for key, (allowed, reason) in demo_set.ACCEPTED_CELLS.items():
        assert allowed and reason and expected[key] not in allowed, key


@pytest.mark.parametrize(
    ("status", "mark"),
    [
        ("unknown", "[accepted:"),
        ("not_met", "[accepted:"),
        ("met", "[NOT ACCEPTED: only unknown, not_met is]"),
    ],
)
def test_only_the_accepted_status_of_a_cell_passes(
    status: str, mark: str
) -> None:
    """ "met" is the fault of one-word years coming back."""
    assert mark in demo.judged_difference("S03", "B2B sales", status)


def test_a_cell_not_listed_is_not_accepted() -> None:
    assert demo.judged_difference("S01", "CRM tool", "unknown") == (
        " [NOT ACCEPTED]"
    )


def test_a_check_run_counts_what_is_not_accepted() -> None:
    row = next(c for c in demo_set.CANDIDATES if c.key == "S03")
    statuses = ["met", *row.expected[1:]]
    judgements = [
        {"skill": req[0], "status": status}
        for req, status in zip(
            REQUIREMENTS[row.posting], statuses, strict=True
        )
    ]
    everyone = [c for c in demo_set.CANDIDATES if c.expected]
    ranked: dict[str, dict] = {}
    pseudonyms = {c.key: c.key for c in everyone}
    for c in everyone:
        own = (
            judgements
            if c.key == "S03"
            else [
                {"skill": req[0], "status": status}
                for req, status in zip(
                    REQUIREMENTS[c.posting], c.expected, strict=True
                )
            ]
        )
        ranked.setdefault(c.posting, {})[c.key] = {"judgements": own}
    misses, cells, same = demo.check_cells(pseudonyms, ranked)
    assert same == cells - 1 and "NOT ACCEPTED" in misses[0]
    got = demo.report(misses, cells, same, [], [])
    assert "0 were accepted beforehand" in got and "1 were not" in got


def test_the_padded_cv_must_stay_below_the_strong_one() -> None:
    padded = next(c for c in demo_set.CANDIDATES if c.key == "S04")
    assert "S01" in padded.below
    assert "S04 ranks below S01" not in demo_set.ACCEPTED_CHECKS


def test_the_too_long_cv_is_too_long_for_the_model() -> None:
    from src.knowledge import requirement_match

    long_cv = next(c for c in demo_set.CANDIDATES if c.refused)
    text = demo.cv_text(long_cv)
    assert requirement_match.too_long(text) != ""
    assert len(text) < 20_000
