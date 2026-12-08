"""The two roles: which step each may take, as the API checks it.

Written before the code ran: only the hiring manager decides, only the
recruiter asks and erases, a name that is no role is refused, and the agent
may still ask. The role is what the caller says; no test here claims a
login for each person.
"""

from pathlib import Path

import pytest

from tests.test_api_m2 import AUTH, Env, invite


def decide(env: Env, number: int, approver: str):
    """Approve a request in the role given."""
    return env.client.post(
        f"/approvals/{number}/decision",
        json={"approve": True, "approver": approver},
        headers=AUTH,
    )


def candidate(env: Env) -> str:
    """Return the pseudonym of a new CV."""
    _, (pseudonym,) = env.fill(["Developer: Python.\nqorvin@example.com"])
    return pseudonym


def asked(env: Env, by: str = "recruiter") -> int:
    """Return the number of a new request for a new CV."""
    made = invite(env, candidate(env), requested_by=by)
    assert made.status_code == 200
    return made.json()["id"]


@pytest.mark.parametrize(
    ("approver", "status"),
    [("recruiter", 403), ("Mallory", 422), ("agent", 422)],
)
def test_only_the_manager_decides(
    tmp_path: Path, approver: str, status: int
) -> None:
    """Another role or no role is refused; the request still waits."""
    env = Env(tmp_path)
    with env.client:
        number = asked(env)
        assert decide(env, number, approver).status_code == status
        listed = env.client.get("/approvals", headers=AUTH).json()
        assert listed[0]["status"] == "pending"
    env.close()


def test_the_record_keeps_the_role(tmp_path: Path) -> None:
    """The role is written in one spelling, whatever case came in."""
    env = Env(tmp_path)
    with env.client:
        number = asked(env, "Recruiter")
        decided = decide(env, number, "MANAGER").json()
        assert decided["requested_by"] == "recruiter"
        assert decided["decided_by"] == "manager"
    env.close()


@pytest.mark.parametrize(
    ("by", "status"),
    [("manager", 403), ("interface", 422), ("agent", 200)],
)
def test_who_may_ask(tmp_path: Path, by: str, status: int) -> None:
    """The manager does not ask; the agent does, under its own label."""
    env = Env(tmp_path)
    with env.client:
        made = invite(env, candidate(env), requested_by=by)
        assert made.status_code == status
    env.close()


@pytest.mark.parametrize(
    ("by", "status"), [("manager", 403), ("Mallory", 422)]
)
def test_only_the_recruiter_erases(
    tmp_path: Path, by: str, status: int
) -> None:
    """A refused erasure leaves the CV where it was."""
    env = Env(tmp_path)
    with env.client:
        pseudonym = candidate(env)
        refused = env.client.delete(
            f"/cvs/{pseudonym}", params={"erased_by": by}, headers=AUTH
        )
        assert refused.status_code == status
        assert env.client.get(f"/cvs/{pseudonym}").status_code == 200
    env.close()


def test_there_is_no_team_to_edit(tmp_path: Path) -> None:
    """No route adds a person."""
    env = Env(tmp_path)
    with env.client:
        reply = env.client.post(
            "/team", json={"name": "Ayse", "role": "x"}, headers=AUTH
        )
        assert reply.status_code == 404
    env.close()
