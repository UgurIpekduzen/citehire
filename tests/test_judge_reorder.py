"""The second look takes a met only with a quote in the CV; no model runs."""

from types import SimpleNamespace

from eval import judge_reorder
from src.knowledge.job_posting import Requirement

CV = "Jane\n\nSkills\nPython\n\nExperience\nBuilt APIs in Python daily\n"
REQ = [Requirement(skill="Python", importance="required", quote="Python")]


def answer(status: str, quote: str = "") -> SimpleNamespace:
    """A judge's answer for one requirement."""
    given = SimpleNamespace(status=status, quote=quote)
    return SimpleNamespace(judgements=[given], calls=1, seconds=1.0)


def judge_of(first: SimpleNamespace, second: SimpleNamespace):
    """A judge that answers the first call with one, the next with two."""
    replies = [first, second]
    return lambda requirements, cv, review=True: replies.pop(0)


def test_a_met_with_a_quote_in_the_cv_is_taken() -> None:
    judge = judge_of(answer("unknown"), answer("met", "Python"))
    row = judge_reorder.second_look(REQ, CV, judge)[0]
    assert (row["first"], row["after"], row["upgraded"]) == (
        "unknown",
        "met",
        True,
    )


def test_a_quote_not_in_the_cv_is_refused() -> None:
    judge = judge_of(answer("unknown"), answer("met", "Rust expert"))
    row = judge_reorder.second_look(REQ, CV, judge)[0]
    assert row["after"] == "unknown" and not row["upgraded"]


def test_a_met_is_not_asked_again() -> None:
    judge = judge_of(answer("met", "Python"), answer("unknown"))
    row = judge_reorder.second_look(REQ, CV, judge)[0]
    assert row["after"] == "met" and row["calls"] == 1


def cell(form: str, status: str) -> dict:
    """One row of a set: a form's first status and its status after."""
    return {
        "id": "a",
        "cell": 0,
        "form": form,
        "first": status,
        "after": "met",
    }


def test_changes_count_forms_against_the_cv_as_it_is() -> None:
    rows = [cell("as it is", "met"), cell("wrapped", "unknown")]
    assert judge_reorder.changes(rows, "first") == (1, 1, 0)
    assert judge_reorder.changes(rows, "after") == (1, 0, 0)
