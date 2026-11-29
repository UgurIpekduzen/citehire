"""How a reading's effect on years and judgements is counted; no model."""

from eval import ocr_impact, ocr_repeat

PAGE = {"set": ocr_repeat.RECUR, "layout": "double", "id": "recur-01"}


def test_pages_are_joined_back_in_order() -> None:
    trials = [
        {**PAGE, "page": 2, "drawn": "d2", "text": "w2"},
        {**PAGE, "page": 1, "drawn": "d1", "text": "w1"},
    ]
    columns = [
        {**PAGE, "page": 1, "found": True, "text": "c1"},
        {**PAGE, "page": 2, "found": False},
    ]
    got = ocr_impact.documents(trials, columns)[0]
    assert got["drawn"] == "d1\n\nd2" and got["columns"] == "c1\n\nw2"


def test_changes_are_counted_against_the_drawn_text() -> None:
    drawn = {"total": 9.0, "years": [3.0, 5.0], "status": ["met", "partial"]}
    other = {"total": 9.0, "years": [4.0, 0.0], "status": ["missing", "met"]}
    rows = [{"drawn": drawn, "whole": other}]
    got = ocr_impact.changes(rows, "whole")
    assert (got["years_up"], got["years_down"], got["total"]) == (1, 1, 0)
    assert (got["status"], got["met_gained"], got["met_lost"]) == (2, 1, 1)


def test_a_requirement_asks_years_of_each_thing() -> None:
    got = ocr_impact.requirements()
    assert [r.skill for r in got] == list(ocr_repeat.THINGS)
    assert {r.min_years for r in got} == {ocr_impact.YEARS}


def test_the_score_follows_the_statuses() -> None:
    assert ocr_impact.score(["met"] * 10) == 1.0
    assert ocr_impact.score(["not_met"] * 10) == 0.0


def test_a_form_is_held_against_the_drawn_text() -> None:
    ten = ["met"] * 10
    rows = [
        {"set": ocr_repeat.RECUR, "id": "a", "drawn": {"status": ten}}
        | {way: {"status": ten} for way in ocr_impact.WAYS}
    ]
    other = ["not_met"] + ten[1:]
    controls = [{"set": ocr_repeat.RECUR, "id": "a", "again": ten}]
    controls[0]["unbroken"] = other
    got = "\n".join(ocr_impact.score_lines(rows, controls))
    assert f"| {ocr_repeat.RECUR} | unbroken | 1 | 1 | 1 | 0.100 |" in got
    assert f"| {ocr_repeat.RECUR} | again | 1 | 0 | 0 | 0.000 |" in got
