"""What a stated figure of years counts for today; no model runs."""

import pytest

from eval import years_figures
from src.knowledge import requirement_match


@pytest.mark.parametrize(
    "case",
    years_figures.CASES,
    ids=[f"case{n}" for n in range(len(years_figures.CASES))],
)
def test_a_case_counts_as_the_limit_says(case: tuple) -> None:
    """A figure of another sentence still counts: a limit written down."""
    group, text, thing, want = case
    got = years_figures.years(text, thing)
    if group in (years_figures.SAME, years_figures.SAME_DATED):
        assert got == want
    else:
        assert got > 0


def test_the_report_names_what_is_wrong() -> None:
    cases = ((years_figures.OTHER, "8 years. Java.", "Java", 0),)
    got = years_figures.report(cases)
    assert "| another sentence, no dated job | 1 | 1 | 8 |" in got
    assert "should give 0, gives 8.0" in got


@pytest.mark.parametrize(
    "case",
    years_figures.WARNINGS,
    ids=[f"warn{n}" for n in range(len(years_figures.WARNINGS))],
)
def test_the_note_stands_where_labelled(case: tuple) -> None:
    text, thing, asked, quote, want = case
    got = years_figures.judged(text, thing, asked, quote)
    assert years_figures.warned(got.note) == want


def test_the_note_changes_no_status_or_quote(monkeypatch) -> None:
    cases = [c[:4] for c in years_figures.WARNINGS]
    with_note = [years_figures.judged(*c) for c in cases]
    monkeypatch.setattr(requirement_match, "warn_apart", lambda j, r, cv: j)
    without = [years_figures.judged(*c) for c in cases]
    assert [(j.status, j.quote) for j in with_note] == [
        (j.status, j.quote) for j in without
    ]
