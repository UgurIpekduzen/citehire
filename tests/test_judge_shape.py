"""The forms keep every word and the counts are right; no model runs."""

import re

import pytest

from eval import judge_shape

TEXT = judge_shape.items()[0]["text"]


def words(text: str) -> list[str]:
    return sorted(re.findall(r"[^\W_]+", text.casefold()))


@pytest.mark.parametrize("form", list(judge_shape.FORMS))
def test_a_form_keeps_every_word(form: str) -> None:
    for item in judge_shape.items():
        shaped = judge_shape.FORMS[form](item["text"])
        assert words(shaped) == words(item["text"]), item["id"]


@pytest.mark.parametrize(
    "form",
    [f for f in judge_shape.FORMS if f not in ("as it is", "again")],
)
def test_a_form_changes_the_shape(form: str) -> None:
    """Else the form tries nothing."""
    assert any(
        judge_shape.FORMS[form](i["text"]) != i["text"]
        for i in judge_shape.items()
    )


def test_the_sections_turn_and_the_top_stays() -> None:
    got = judge_shape.reordered("Top line\n\nSKILLS\nSQL\n\nEDUCATION\nBSc")
    assert got == "Top line\n\nEDUCATION\nBSc\n\nSKILLS\nSQL"


def test_tidying_joins_what_a_narrow_page_broke() -> None:
    for item in judge_shape.format_items():
        narrow = judge_shape.FORMS["wrapped at 40"](item["text"])
        assert words(judge_shape.tidy(narrow)) == words(item["text"])
    got = judge_shape.tidy("Built the pages of the\nintranet  \n\n\nDone")
    assert got == "Built the pages of the intranet\n\nDone"


def test_what_tidying_changes_is_counted() -> None:
    cell = {"id": "x", "cell": 0, "kind": "direct", "expected": "met"}
    plain = [
        {**cell, "form": "as it is", "status": "met"},
        {**cell, "form": "wrapped at 40", "status": "unknown"},
    ]
    tidy_rows = [
        {**cell, "form": "as it is", "status": "partial"},
        {**cell, "form": "wrapped at 40", "status": "partial"},
    ]
    got = "\n".join(judge_shape.tidy_lines([("format", plain, tidy_rows)]))
    assert "| format | as it is | 1 | 1 | 0 | 1/1 | - |" in got
    assert "| format | tidied | 0 | 0 | 0 | 0/1 | 1 |" in got


def test_a_quote_names_the_thing_by_its_words() -> None:
    assert judge_shape.names_it("the release process", "Release process v2")
    assert not judge_shape.names_it("the release process", "Planned the jobs")


def test_the_long_set_asks_for_years() -> None:
    items = judge_shape.long_items()
    assert len(items) == 2 * judge_shape.LONG_PEOPLE
    assert all(r.min_years for i in items for r in i["requirements"])


def test_refused_quotes_and_unnamed_mets_count() -> None:
    cell = {"id": "x", "cell": 0, "kind": "years", "expected": ""}
    rows = [
        {**cell, "form": "as it is", "status": "met", "note": "", "names": 0},
        {**cell, "form": "again", "status": "unknown", "names": False}
        | {"note": "met: quote not in CV"},
    ]
    got = "\n".join(judge_shape.long_lines(rows))
    assert "| as it is | 1 | 0 | 0 | 0 | 0 | 1 | 1 |" in got
    assert "| again | 1 | 1 | 0 | 1 | 1 | 0 | 0 |" in got


def test_a_changed_status_is_counted(monkeypatch, tmp_path) -> None:
    monkeypatch.setattr(judge_shape, "LONG_PATH", tmp_path / "none.json")
    monkeypatch.setattr(judge_shape, "ROWS_PATH", tmp_path / "rows.json")
    cell = {"id": "F01-standard", "cell": 0, "kind": "direct"}
    cell |= {"expected": "met"}
    rows = [
        {**cell, "form": "as it is", "status": "met"},
        {**cell, "form": "again", "status": "met"},
        {**cell, "form": "no bullets", "status": "unknown"},
    ]
    got = judge_shape.report(rows)
    assert "| no bullets | 1 | 1 | 0 | 1 | 0 | 1 |" in got
    assert "| again | 1 | 0 | 0 | 0 | 1 | 0 |" in got
    assert "met to unknown (expected met)" in got
