"""The hiring team: the only names a decision or an erasure may carry.

Written before the code ran: an empty list or a name not on it refuses a
decision and an erasure; two spellings of one name are one person, and the
record keeps the list's spelling; the one who asked may not decide under
another case of the name; a full name is refused as a label; taking a person
off the list leaves what they did in the records.
"""

from pathlib import Path

import pytest

from src.api.repository import Repository, TeamError
from tests.test_api_m2 import AUTH, Env, invite


def decide(env: Env, number: int, approver: str):
    """Approve a request in the name given."""
    return env.client.post(
        f"/approvals/{number}/decision",
        json={"approve": True, "approver": approver},
        headers=AUTH,
    )


def asked(env: Env, by: str = "Recruiter") -> int:
    """Return the number of a new request for a new CV."""
    _, (pseudonym,) = env.fill(["Developer: Python.\nqorvin@example.com"])
    made = invite(env, pseudonym, requested_by=by)
    assert made.status_code == 200
    return made.json()["id"]


def add(env: Env, name: str, role: str = "Recruiter"):
    """Add a person through the API."""
    return env.client.post(
        "/team", json={"name": name, "role": role}, headers=AUTH
    )


def test_an_empty_team_refuses_a_decision(tmp_path: Path) -> None:
    """With no team, a decision has no one to be made by: 409."""
    env = Env(tmp_path, team=())
    with env.client:
        number = asked(env)
        refused = decide(env, number, "Ayse")
        assert refused.status_code == 409
        assert "team list is empty" in refused.text
    env.close()


def test_a_name_off_the_team_cannot_decide(tmp_path: Path) -> None:
    """A name the team does not hold is refused; the request still waits."""
    env = Env(tmp_path)
    with env.client:
        number = asked(env)
        assert decide(env, number, "Mallory").status_code == 422
        listed = env.client.get("/approvals", headers=AUTH).json()
        assert listed[0]["status"] == "pending"
    env.close()


def test_a_name_off_the_team_cannot_erase(tmp_path: Path) -> None:
    """An erasure in the name of someone not on the team is refused."""
    env = Env(tmp_path)
    with env.client:
        _, (pseudonym,) = env.fill(["Developer: Python."])
        refused = env.client.delete(
            f"/cvs/{pseudonym}", params={"erased_by": "Mallory"}, headers=AUTH
        )
        assert refused.status_code == 422
        assert env.client.get(f"/cvs/{pseudonym}").status_code == 200
    env.close()


def test_the_record_keeps_the_list_spelling(tmp_path: Path) -> None:
    """'REVIEWER' decides as 'reviewer', the way the list writes it."""
    env = Env(tmp_path)
    with env.client:
        number = asked(env)
        made = decide(env, number, "  REVIEWER ")
        assert made.status_code == 200
        assert made.json()["decided_by"] == "reviewer"
    env.close()


def test_the_asker_cannot_decide_in_another_case(tmp_path: Path) -> None:
    """The one who asked is the same person in any case: 409."""
    env = Env(tmp_path)
    with env.client:
        number = asked(env, by="recruiter")
        listed = env.client.get("/approvals", headers=AUTH).json()
        assert listed[0]["requested_by"] == "Recruiter"
        assert decide(env, number, "RECRUITER").status_code == 409
    env.close()


def test_a_program_may_still_ask(tmp_path: Path) -> None:
    """A request from a program keeps its label; a person decides it."""
    env = Env(tmp_path)
    with env.client:
        number = asked(env, by="agent")
        listed = env.client.get("/approvals", headers=AUTH).json()
        assert listed[0]["requested_by"] == "agent"
        assert decide(env, number, "reviewer").status_code == 200
    env.close()


def test_the_team_is_added_changed_and_removed(tmp_path: Path) -> None:
    """The four routes keep the list; unknown ids are 404."""
    env = Env(tmp_path, team=())
    with env.client:
        made = add(env, "Selin", "Technical reviewer")
        assert made.status_code == 200
        member = made.json()
        assert member["name"] == "Selin"
        changed = env.client.put(
            f"/team/{member['id']}",
            json={"name": "Selin", "role": "Hiring manager"},
            headers=AUTH,
        )
        assert changed.json()["role"] == "Hiring manager"
        listed = env.client.get("/team", headers=AUTH).json()
        assert [(m["name"], m["role"]) for m in listed] == [
            ("Selin", "Hiring manager")
        ]
        gone = env.client.delete(f"/team/{member['id']}", headers=AUTH)
        assert gone.json() == {"id": member["id"], "removed": True}
        assert env.client.get("/team", headers=AUTH).json() == []
        assert env.client.delete("/team/999", headers=AUTH).status_code == 404
        again = env.client.put(
            "/team/999", json={"name": "Ali", "role": "x"}, headers=AUTH
        )
        assert again.status_code == 404
    env.close()


def test_one_name_is_one_person_in_any_case(tmp_path: Path) -> None:
    """A second 'ayse' is refused, on adding and on renaming."""
    env = Env(tmp_path, team=())
    with env.client:
        assert add(env, "Ayse").status_code == 200
        assert add(env, "AYSE").status_code == 409
        other = add(env, "Mert").json()
        renamed = env.client.put(
            f"/team/{other['id']}",
            json={"name": "ayse", "role": "Recruiter"},
            headers=AUTH,
        )
        assert renamed.status_code == 409
    env.close()


@pytest.mark.parametrize(
    "body",
    [
        {"name": "Ayşe Yılmaz", "role": "Recruiter"},
        {"name": "someone@example.com", "role": "Recruiter"},
        {"name": "Ayse\nApproved", "role": "Recruiter"},
        {"name": "Ayse", "role": ""},
        {"name": "", "role": "Recruiter"},
    ],
)
def test_a_bad_member_is_refused(tmp_path: Path, body: dict) -> None:
    """A full name, an address, a line break or an empty field: 422."""
    env = Env(tmp_path, team=())
    with env.client:
        refused = env.client.post("/team", json=body, headers=AUTH)
        assert refused.status_code == 422
        assert env.client.get("/team", headers=AUTH).json() == []
    env.close()


@pytest.mark.parametrize("method", ["get", "post", "put", "delete"])
def test_the_team_needs_the_token(tmp_path: Path, method: str) -> None:
    """Without the API token no route of the team answers."""
    env = Env(tmp_path)
    with env.client:
        path = "/team" if method in ("get", "post") else "/team/1"
        options = {} if method in ("get", "delete") else {"json": {}}
        reply = getattr(env.client, method)(path, **options)
        assert reply.status_code == 401
    env.close()


def test_a_removed_person_stays_in_the_records(tmp_path: Path) -> None:
    """Taking a person off the list changes nothing they decided."""
    env = Env(tmp_path)
    with env.client:
        number = asked(env)
        assert decide(env, number, "Deniz").status_code == 200
        team = env.client.get("/team", headers=AUTH).json()
        deniz = next(m for m in team if m["name"] == "Deniz")
        env.client.delete(f"/team/{deniz['id']}", headers=AUTH)
        listed = env.client.get("/approvals", headers=AUTH).json()
        assert listed[0]["decided_by"] == "Deniz"
        pseudonym = listed[0]["pseudonym"]
        refused = env.client.delete(
            f"/cvs/{pseudonym}", params={"erased_by": "Deniz"}, headers=AUTH
        )
        assert refused.status_code == 422
    env.close()


def test_the_team_survives_a_restart(tmp_path: Path) -> None:
    """The list is kept in the repository file."""
    path, key = tmp_path / "work.db", "k" * 64
    first = Repository(path, key)
    first.add_member("Selin", "Recruiter")
    first.close()
    second = Repository(path, key)
    assert [m.name for m in second.team()] == ["Selin"]
    with pytest.raises(TeamError):
        second.add_member("selin", "Recruiter")
    second.close()
