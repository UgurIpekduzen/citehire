"""The card marks a met that rests on a list of skills alone."""

from pathlib import Path

import pytest

from src.api import app as api
from src.knowledge import ranking, requirement_match
from src.knowledge.job_posting import Requirement
from tests.test_api_m2 import Env

LISTED = (
    "Skills: Python, SQL, Terraform, Docker.\n"
    "Analyst at Acme, 2020 - 2023: built the reports in SQL."
)
USED = "Analyst at Acme, 2020 - 2023: built the reports in Python and SQL."


@pytest.fixture
def env(tmp_path: Path):
    built = Env(tmp_path)
    with built.client:
        yield built
    built.store.close()


def card(env: Env, posting_id: str, pseudonym: str) -> dict:
    """The card of one candidate."""
    return env.client.get(
        f"/postings/{posting_id}/candidates/{pseudonym}/card"
    ).json()


def test_a_listed_met_is_marked(env: Env) -> None:
    """Python and Terraform stand only in the list; SQL in a job too."""
    posting_id, (pseudonym,) = env.fill([LISTED])
    items = {i["skill"]: i for i in card(env, posting_id, pseudonym)["items"]}
    assert items["Python"]["status"] == "met"
    assert items["Python"]["list_only"] is True
    assert items["Terraform"]["list_only"] is True
    assert items["SQL"]["list_only"] is False


def test_a_met_used_in_a_job_is_not_marked(env: Env) -> None:
    """A quote that a job's line holds is no list."""
    posting_id, (pseudonym,) = env.fill([USED])
    items = card(env, posting_id, pseudonym)["items"]
    assert not any(i["list_only"] for i in items)


def test_the_mark_changes_no_score(env: Env) -> None:
    """The card's score and status are the ranking's."""
    posting_id, (listed, used) = env.fill([LISTED, USED])
    ranked = {
        c["pseudonym"]: c
        for c in env.client.get(f"/postings/{posting_id}/ranking").json()[
            "candidates"
        ]
    }
    for pseudonym in (listed, used):
        shown = card(env, posting_id, pseudonym)
        assert shown["score"] == ranked[pseudonym]["score"]
        assert shown["rank"] == ranked[pseudonym]["rank"]


def test_only_a_plain_met_is_marked() -> None:
    """A partial, an unknown and a requirement of years stay unmarked."""
    plain = Requirement(skill="CRM", importance="required", quote="CRM")
    years = Requirement(
        skill="CRM", importance="required", quote="CRM", min_years=2
    )
    cv = "Skills: CRM, negotiation, closing, networking."
    item = ranking.Ranked(
        "C-1",
        0.5,
        0.5,
        0.0,
        (
            requirement_match.Judgement("CRM", "met", "CRM"),
            requirement_match.Judgement("CRM", "partial", "CRM"),
            requirement_match.Judgement("CRM", "unknown", ""),
            requirement_match.Judgement("CRM", "met", "CRM"),
        ),
    )
    marks = api.list_only_marks([plain, plain, plain, years], item, cv)
    assert marks == [True, False, False, False]
