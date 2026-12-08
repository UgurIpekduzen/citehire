"""A person answers a warned requirement of years; no model runs."""

from pathlib import Path

import pytest

from src.api.repository import Repository
from src.knowledge import ranking, requirement_match, years_check
from src.knowledge.job_posting import Requirement
from tests.test_api import POSTING
from tests.test_api_m2 import AUTH, TOKEN, Env, invite

WARNED = f"{requirement_match.APART}: 11 of 15 years are shown with it"


class WarnedJudge:
    """Every requirement the CV names is met; Python's met is warned."""

    def __call__(self, requirements: list[Requirement], cv: str):
        judgements = []
        for requirement in requirements:
            found = requirement.skill.casefold() in cv.casefold()
            note = WARNED if found and requirement.skill == "Python" else ""
            judgements.append(
                requirement_match.Judgement(
                    requirement.skill,
                    "met" if found else "unknown",
                    requirement.skill if found else "",
                    note,
                )
            )
        return requirement_match.CvResult(tuple(judgements), 1, 1, 1, 0.1)


# A CV that can be sent to: it holds an address.
REACHABLE = "qorvin.zayde@example.com\n\nDeveloper: Python and SQL."


@pytest.fixture
def env(tmp_path: Path):
    built = Env(tmp_path, judge=WarnedJudge())
    with built.client:
        yield built
    built.store.close()


def ranked(env: Env, posting_id: str) -> list[dict]:
    reply = env.client.get(f"/postings/{posting_id}/ranking")
    return reply.json()["candidates"]


def python_of(env: Env, posting_id: str) -> dict:
    return ranked(env, posting_id)[0]["judgements"][0]


def filled(env: Env, text: str = "Developer: Python and SQL.") -> tuple:
    posting_id, (pseudonym,) = env.fill([text])
    ranked(env, posting_id)
    return posting_id, pseudonym


def check(env: Env, posting_id: str, pseudonym: str, **body):
    given = {"skill": "Python", "choice": "met", "decided_by": "recruiter"}
    return env.client.post(
        f"/postings/{posting_id}/candidates/{pseudonym}/checks",
        json=given | body,
        headers=body.pop("headers", AUTH),
    )


def approve(env: Env, number: int):
    return env.client.post(
        f"/approvals/{number}/decision",
        json={"approver": "manager", "approve": True},
        headers=AUTH,
    )


def test_a_warned_met_waits_and_keeps_its_credit(env: Env) -> None:
    posting_id, _ = filled(env)
    got = ranked(env, posting_id)[0]
    assert got["judgements"][0]["status"] == "met"
    assert got["judgements"][0]["note"] == WARNED


def test_lowering_it_lowers_the_score(env: Env) -> None:
    posting_id, pseudonym = filled(env)
    before = ranked(env, posting_id)[0]["score"]
    assert check(env, posting_id, pseudonym, choice="partial").is_success
    got = ranked(env, posting_id)[0]
    assert got["judgements"][0]["status"] == "partial"
    assert years_check.LOWERED in got["judgements"][0]["note"]
    assert got["score"] < before
    card = env.client.get(
        f"/postings/{posting_id}/candidates/{pseudonym}/card"
    ).json()
    assert card["score"] == round(got["score"], 3)


def test_the_newest_answer_counts(env: Env) -> None:
    posting_id, pseudonym = filled(env)
    check(env, posting_id, pseudonym, choice="partial")
    check(env, posting_id, pseudonym, choice="met")
    got = python_of(env, posting_id)
    assert got["status"] == "met" and years_check.CONFIRMED in got["note"]


def test_the_order_follows_the_answer(env: Env) -> None:
    posting_id, (warned, plain) = env.fill(
        ["Developer: Python and SQL.", "Analyst: SQL and python skills."]
    )
    first = ranked(env, posting_id)[0]["pseudonym"]
    check(env, posting_id, first, choice="partial")
    assert ranked(env, posting_id)[0]["pseudonym"] != first
    assert {warned, plain} == {c["pseudonym"] for c in ranked(env, posting_id)}


def test_an_invitation_waits_for_the_answer(env: Env) -> None:
    posting_id, pseudonym = filled(env)
    number = invite(env, pseudonym).json()["id"]
    refused = approve(env, number)
    assert refused.status_code == 409
    assert "Python" in refused.json()["detail"]
    check(env, posting_id, pseudonym)
    assert approve(env, number).is_success


def test_a_rejection_is_not_held_back(env: Env) -> None:
    _, pseudonym = filled(env)
    number = invite(env, pseudonym).json()["id"]
    reply = env.client.post(
        f"/approvals/{number}/decision",
        json={"approver": "manager", "approve": False},
        headers=AUTH,
    )
    assert reply.is_success


def test_the_send_is_held_back_too(env: Env) -> None:
    """The pool may be judged after the approval was given."""
    posting_id, (pseudonym,) = env.fill([REACHABLE])
    number = invite(env, pseudonym).json()["id"]
    assert approve(env, number).is_success
    ranked(env, posting_id)
    reply = env.client.post(f"/approvals/{number}/send", headers=AUTH)
    assert reply.status_code == 409 and not env.sink.messages
    check(env, posting_id, pseudonym)
    sent = env.client.post(f"/approvals/{number}/send", headers=AUTH)
    assert sent.is_success and len(env.sink.messages) == 1


def test_another_posting_holds_the_invitation_too(env: Env) -> None:
    first, pseudonym = filled(env)
    check(env, first, pseudonym)
    second = env.client.post("/postings", json={"text": POSTING}).json()
    ranked(env, second["posting_id"])
    number = invite(env, pseudonym).json()["id"]
    assert approve(env, number).status_code == 409


def test_new_requirements_make_the_answer_void(env: Env) -> None:
    posting_id, pseudonym = filled(env)
    check(env, posting_id, pseudonym, choice="partial")
    reply = env.client.put(
        f"/postings/{posting_id}/requirements",
        json={
            "requirements": [
                {"skill": "Python", "importance": "required", "min_years": 15}
            ]
        },
    )
    assert reply.is_success
    assert python_of(env, posting_id)["note"] == WARNED


def test_another_judge_makes_the_answer_void() -> None:
    old = Repository(stamp="a")
    old.add_check("P-1", "C-1", "text", "Python", "met", "Deniz")
    assert old.checks("P-1", "C-1", "text") == {"Python": "met"}
    old.stamp = "b"
    assert old.checks("P-1", "C-1", "text") == {}


@pytest.mark.parametrize(
    "key",
    [("P-2", "C-1", "text"), ("P-1", "C-2", "text"), ("P-1", "C-1", "x")],
)
def test_an_answer_holds_for_one_place_only(key: tuple) -> None:
    repository = Repository()
    repository.add_check("P-1", "C-1", "text", "Python", "met", "Deniz")
    assert repository.checks(*key) == {}


def test_erasing_the_candidate_removes_the_answers(env: Env) -> None:
    posting_id, pseudonym = filled(env)
    check(env, posting_id, pseudonym)
    gone = env.client.delete(
        f"/cvs/{pseudonym}", params={"erased_by": "recruiter"}, headers=AUTH
    )
    assert gone.is_success
    rows = env.app.state.services.repository.connection.execute(
        "SELECT COUNT(*) FROM years_check"
    ).fetchone()
    assert rows == (0,)


@pytest.mark.parametrize(
    "headers", [{}, {"Authorization": "Bearer " + "x" * len(TOKEN)}]
)
def test_an_answer_needs_the_token(env: Env, headers: dict) -> None:
    posting_id, pseudonym = filled(env)
    reply = env.client.post(
        f"/postings/{posting_id}/candidates/{pseudonym}/checks",
        json={"skill": "Python", "choice": "met", "decided_by": "recruiter"},
        headers=headers,
    )
    assert reply.status_code == 401


@pytest.mark.parametrize(
    ("body", "status"),
    [
        ({"skill": "SQL"}, 409),
        ({"skill": "Cobol"}, 409),
        ({"choice": "not_met"}, 422),
        ({"decided_by": ""}, 422),
        ({"decided_by": "someone@example.com"}, 422),
        ({"decided_by": "Deniz\nApproved"}, 422),
        ({"decided_by": "Mallory"}, 422),
    ],
)
def test_a_bad_answer_is_refused(env: Env, body: dict, status: int) -> None:
    posting_id, pseudonym = filled(env)
    assert check(env, posting_id, pseudonym, **body).status_code == status
    assert python_of(env, posting_id)["note"] == WARNED


def test_an_answer_leaves_a_plain_judgement_alone() -> None:
    plain = requirement_match.Judgement("SQL", "met", "SQL")
    assert years_check.answered(plain, "partial") == plain
    assert not years_check.pending(plain)


def test_the_judged_text_is_what_the_ranking_judges() -> None:
    posting = "You will build and run our data services every single day."
    cv = f"Developer: Python.\n{posting}"
    assert ranking.judged_text(posting, cv).strip() == "Developer: Python."


def test_a_move_is_not_held_back(env: Env) -> None:
    posting_id, (pseudonym,) = env.fill([REACHABLE])
    number = invite(env, pseudonym).json()["id"]
    approve(env, number)
    env.client.post(f"/approvals/{number}/send", headers=AUTH)
    ranked(env, posting_id)
    cancel = env.client.post(
        f"/approvals/interviews/{number}/cancel",
        json={"requested_by": "agent"},
        headers=AUTH,
    )
    assert approve(env, cancel.json()["id"]).is_success
