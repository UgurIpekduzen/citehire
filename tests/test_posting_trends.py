import json
from types import SimpleNamespace

from eval import posting_trends as trends
from eval import postings, run_extraction

TEXT = "We build agents.\nYou know Python and have used Docker.\n"
REPLY = {
    "text": TEXT,
    "expected": [
        {"skill": "Python", "importance": "required", "min_years": None},
        {"skill": "Docker", "importance": "preferred", "min_years": None},
        {"skill": "Rust", "importance": "required", "min_years": None},
    ],
}


def test_a_reply_with_fences_is_read() -> None:
    reply = "```json\n" + json.dumps(REPLY) + "\n```"
    assert trends.parse(reply)["text"] == TEXT


def test_a_reply_that_is_not_json_is_none() -> None:
    assert trends.parse("here is your posting") is None
    assert trends.parse("[1, 2]") is None


def test_an_item_not_in_its_own_text_is_dropped() -> None:
    example = trends.entry("faq", "English", "en", REPLY)
    assert [e.skill for e in example.expected] == ["Python", "Docker"]
    assert example.id == "trend-faq-en"


def test_a_reply_with_no_usable_item_is_none() -> None:
    bad = {"text": TEXT, "expected": [{"skill": "Rust", "importance": "x"}]}
    assert trends.entry("faq", "English", "en", bad) is None
    assert trends.entry("faq", "English", "en", {"expected": []}) is None


def test_the_look_is_read_back_from_the_id() -> None:
    example = trends.entry("table-levels", "Turkish", "tr", REPLY)
    assert trends.trend_of(example) == "table-levels"
    assert example.language == "tr"


def test_make_asks_each_look_in_each_language(monkeypatch) -> None:
    sent = []
    gate = SimpleNamespace(
        send=lambda request, client: sent.append(request) or json.dumps(REPLY)
    )
    made = trends.make(lambda text: "", gate)
    assert len(sent) == len(trends.TRENDS) * len(trends.LANGUAGES)
    assert len(made) == len(sent)
    assert {r.purpose for r in sent} == {"eval"}
    assert all(r.provenance.value == "generated" for r in sent)


def test_the_set_is_saved_and_read_back(tmp_path) -> None:
    example = trends.entry("faq", "English", "en", REPLY)
    path = tmp_path / "set.jsonl"
    trends.save([example], path)
    assert postings.load(path)[0].id == example.id


def test_the_report_has_a_line_for_each_look() -> None:
    example = trends.entry("faq", "English", "en", REPLY)
    outcome = run_extraction.match(
        run_extraction.job_posting.Extraction("t", (), (), (), 1, 1, 0.1),
        example,
    )
    lines = trends.report([("faq", outcome)])
    assert any(line.startswith("faq") for line in lines)
