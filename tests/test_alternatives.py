"""Tests of the requirements a posting offers as alternatives."""

import pytest

from src.knowledge import alternatives, ranking, requirement_match
from src.knowledge.job_posting import Requirement


def item(skill: str, quote: str, importance: str = "required") -> Requirement:
    """Make one requirement."""
    return Requirement(skill=skill, importance=importance, quote=quote)


def groups(line: str, *skills: str) -> list[str | None]:
    """Return the group of each skill of a one-line posting."""
    found = alternatives.grouped(line, [item(s, line) for s in skills])
    return [r.group for r in found]


@pytest.mark.parametrize(
    ("line", "skills"),
    [
        ("Python or Go (central)", ("Python", "Go")),
        ("3 years in data science, ML or AI", ("data science", "ML", "AI")),
        ("Fanuc veya Siemens kontrol", ("Fanuc", "Siemens")),
        ("Python'a ya da Go'ya hâkim", ("Python", "Go")),
        ("OpenAI, Gemini, or Claude APIs", ("OpenAI", "Gemini", "Claude")),
        ("**Snowflake** or **Databricks**.", ("Snowflake", "Databricks")),
    ],
)
def test_a_choice_makes_one_group(line: str, skills: tuple[str, ...]) -> None:
    """Names joined by commas and an "or" share a group."""
    assert groups(line, *skills) == ["alt-1"] * len(skills)


@pytest.mark.parametrize(
    "line",
    [
        "Python and Go",
        "Python, Go",
        "Python ve Go",
        "Python, plus Go",
        "Django/Go",
        "Python, or if you must, Go",
    ],
)
def test_without_a_choice_nothing_is_grouped(line: str) -> None:
    """A list that demands every name stays as it was."""
    names = line.replace("/", " ").replace(",", " ").split()
    skills = [n for n in names if n in ("Python", "Go", "Django")]
    assert groups(line, *skills) == [None, None]


def test_a_list_goes_on_past_a_made_choice() -> None:
    """ "Django or Flask, Pydantic" demands Pydantic by itself."""
    line = "Django or Flask, Pydantic"
    got = groups(line, "Django", "Flask", "Pydantic")
    assert got == ["alt-1", "alt-1", None]


def test_an_and_before_a_choice_stands_apart() -> None:
    """ "SQL, and Python or Go" demands SQL."""
    got = groups("SQL, and Python or Go", "SQL", "Python", "Go")
    assert got == [None, "alt-1", "alt-1"]


def test_a_skill_demanded_elsewhere_stays_alone() -> None:
    """An item belongs to the line its quote is from."""
    posting = "Strong Python.\nPython or Go for tooling."
    items = [
        item("Python", "Strong Python."),
        item("Go", "Python or Go for tooling."),
    ]
    got = alternatives.grouped(posting, items)
    assert [r.group for r in got] == [None, None]


def test_two_importances_are_not_grouped() -> None:
    """A wished-for name is no way to meet a demanded one."""
    line = "Python or Go"
    got = alternatives.grouped(
        line, [item("Python", line), item("Go", line, "preferred")]
    )
    assert [r.group for r in got] == [None, None]


def test_a_group_counts_once_with_its_best_credit() -> None:
    """One of two alternatives met and SQL missing is half the score."""
    requirements = [
        item("Python", "q").model_copy(update={"group": "alt-1"}),
        item("Go", "q").model_copy(update={"group": "alt-1"}),
        item("SQL", "q"),
    ]
    judgements = tuple(
        requirement_match.Judgement(r.skill, status, "")
        for r, status in zip(
            requirements, ("not_met", "met", "not_met"), strict=True
        )
    )
    cover = ranking.coverage(requirements, judgements, ranking.DEFAULT_WEIGHTS)
    assert cover == 0.5
