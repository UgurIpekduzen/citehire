"""The years of a thing come from the jobs that name the whole of it."""

from datetime import date

import pytest

from eval import years_scope
from src.knowledge import experience, requirement_match
from src.knowledge.job_posting import Requirement

TODAY = date(2026, 11, 30)


def years(thing: str, job: str) -> float | None:
    text = f"EXPERIENCE\n{job}    2015 - 2021"
    shown = experience.years_for(text, thing, TODAY)
    return shown.years if shown else None


@pytest.mark.parametrize(
    ("thing", "job"),
    [(t, j) for t, j, _ in years_scope.CASES[: years_scope.FIRST_FIVE]],
)
def test_one_shared_word_counts_no_years(thing: str, job: str) -> None:
    assert years(thing, job) is None


@pytest.mark.parametrize(
    ("thing", "job"),
    [
        ("project management", "Project Manager, Acme"),
        ("manual testing", "Manual Test Engineer, Acme"),
        ("team lead", "Team Leader, Acme"),
        ("Java", "Java Developer, Acme"),
        ("analyst role", "Business Analyst, Acme"),
    ],
)
def test_the_whole_thing_counts_its_years(thing: str, job: str) -> None:
    assert years(thing, job) == 6


@pytest.mark.parametrize(
    "cases", [years_scope.CASES, years_scope.HELD_OUT], ids=["first", "held"]
)
def test_no_case_that_should_not_counts(cases) -> None:
    rule = "application"
    assert not [
        (t, j)
        for t, j, should in cases
        if not should and years_scope.counts(rule, t, j)
    ]


def requirement() -> Requirement:
    return Requirement(
        skill="release process",
        importance="required",
        min_years=3,
        quote="3 years of release process",
    )


JOB = "Release Process Lead 2015 - 2021\n- Ran releases"
CV = f"SUMMARY\nPlanned backup jobs for outside partners\n\n{JOB}"


def settled(quote: str, cv: str = CV) -> requirement_match.Judgement:
    shown = experience.Shown(6.0, "dates", (JOB,))
    judgement = requirement_match.Judgement("release process", "met", quote)
    return requirement_match.settle_years(requirement(), judgement, shown, cv)


def test_a_quote_from_a_counted_job_stands() -> None:
    got = settled("Ran releases")
    assert got.status == "met" and got.quote == "Ran releases"


def test_a_quote_about_something_else_is_replaced() -> None:
    """The status stays; the line the years come from is shown."""
    got = settled("Planned backup jobs for outside partners")
    assert got.status == "met"
    assert got.quote == "Release Process Lead 2015 - 2021"
    assert got.note == requirement_match.EVIDENCE_NOTE


def test_a_quote_that_names_the_thing_stands() -> None:
    got = settled("Six years of release process work")
    assert got.quote == "Six years of release process work"


def test_no_line_to_show_leaves_it_unknown() -> None:
    got = settled("Planned backup jobs", cv="Planned backup jobs")
    assert got.status == "unknown" and "no line shows" in got.note


def test_the_whole_cv_count_asks_no_place() -> None:
    shown = experience.Shown(6.0, "dates from 2015 to 2021")
    judgement = requirement_match.Judgement("x", "met", "any words")
    got = requirement_match.settle_years(
        requirement(), judgement, shown, "any words"
    )
    assert got.status == "met"
