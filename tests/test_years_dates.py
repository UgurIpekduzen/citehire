"""Dates under a line count as a job or a study; no model runs."""

import pytest

from eval import years_dates


@pytest.mark.parametrize(
    "case",
    years_dates.CASES,
    ids=[f"case{n}" for n in range(len(years_dates.CASES))],
)
def test_a_labelled_case_gives_its_years(case: tuple) -> None:
    _, text, want = case
    assert years_dates.years(text) == want


def test_the_report_names_what_is_wrong() -> None:
    cases = ((years_dates.STUDY, "Analyst, Acme 2015 - 2019", 0),)
    got = years_dates.report(cases)
    assert "| study | 1 | 2 | 1 |" in got
    assert "should give 0, gives 4.0" in got
