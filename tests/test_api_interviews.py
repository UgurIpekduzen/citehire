"""The interviews endpoints: a sent invitation, moved or cancelled."""

import json
from pathlib import Path

import pytest
from icalendar import Calendar

from eval import identity_cases
from src.approval import audit
from tests.slots import workday
from tests.test_api_m2 import AUTH, Env, invite

LATER = workday(9).isoformat()


def decide(env: Env, number: int, approve: bool = True):
    return env.client.post(
        f"/approvals/{number}/decision",
        json={"approve": approve, "approver": "reviewer", "note": ""},
        headers=AUTH,
    )


def send(env: Env, number: int):
    return env.client.post(f"/approvals/{number}/send", headers=AUTH)


def interviews(env: Env) -> list[dict]:
    reply = env.client.get("/approvals/interviews", headers=AUTH)
    assert reply.status_code == 200
    return reply.json()


def sent_interview(env: Env) -> tuple[int, object]:
    """Add a candidate, invite and send; return the number and the case."""
    case = identity_cases.make_case("classic", identity_cases.SEED)
    pseudonym = env.client.post("/cvs", json={"text": case.text}).json()[
        "pseudonym"
    ]
    number = invite(env, pseudonym).json()["id"]
    decide(env, number)
    assert send(env, number).status_code == 200
    return number, case


def reschedule(env: Env, number: int, **overrides):
    body = {"starts_at": LATER, "minutes": 30, "location": "B", **overrides}
    return env.client.post(
        f"/approvals/interviews/{number}/reschedule",
        json=body,
        headers=AUTH,
    )


def cancel(env: Env, number: int):
    return env.client.post(
        f"/approvals/interviews/{number}/cancel", json={}, headers=AUTH
    )


def test_a_sent_invitation_is_listed_as_an_interview(tmp_path: Path) -> None:
    env = Env(tmp_path)
    with env.client:
        assert interviews(env) == []
        number, _ = sent_interview(env)
        (found,) = interviews(env)
        assert found["id"] == number and found["state"] == "scheduled"
        assert found["changes"] == 0 and found["open_change"] is None
        assert found["location"] == "Room 4"
    env.close()


def test_an_invitation_that_is_not_sent_is_not_listed(tmp_path: Path) -> None:
    env = Env(tmp_path)
    with env.client:
        pseudonym = env.client.post(
            "/cvs", json={"text": "Backend developer. Python."}
        ).json()["pseudonym"]
        number = invite(env, pseudonym).json()["id"]
        assert interviews(env) == []
        assert reschedule(env, number).status_code == 404
    env.close()


def test_a_reschedule_goes_through_a_decision_and_updates_the_entry(
    tmp_path: Path,
) -> None:
    env = Env(tmp_path)
    with env.client:
        number, case = sent_interview(env)
        env.sink.messages.clear()
        asked = reschedule(env, number)
        assert asked.status_code == 200
        change = asked.json()
        assert (
            change["action"] == "reschedule" and change["parent_id"] == number
        )
        assert change["status"] == "pending" and not change["sent"]
        # Nothing goes out before the decision.
        assert send(env, change["id"]).status_code == 409
        assert env.sink.messages == []
        (waiting,) = interviews(env)
        assert waiting["open_change"]["id"] == change["id"]
        assert decide(env, change["id"]).status_code == 200
        assert send(env, change["id"]).status_code == 200
        assert send(env, change["id"]).status_code == 409
        (moved,) = interviews(env)
        assert moved["changes"] == 1 and moved["minutes"] == 30
        assert moved["location"] == "B" and moved["open_change"] is None
    (message,) = env.sink.messages
    assert case.email in message["To"]
    part = next(message.iter_attachments())
    (event,) = Calendar.from_ical(part.get_content()).walk("VEVENT")
    assert str(event["UID"]) == f"approval-{number}@citehire.local"
    assert int(event["SEQUENCE"]) == 1
    report = audit.audit(env.store)
    assert report.findings == () and report.carried_out == 2
    env.close()


def test_a_cancel_goes_through_a_decision_and_closes_the_interview(
    tmp_path: Path,
) -> None:
    env = Env(tmp_path)
    with env.client:
        number, _ = sent_interview(env)
        env.sink.messages.clear()
        change = cancel(env, number).json()
        assert change["action"] == "cancel"
        assert env.sink.messages == []
        decide(env, change["id"])
        assert send(env, change["id"]).status_code == 200
        (closed,) = interviews(env)
        assert closed["state"] == "cancelled" and closed["changes"] == 1
        assert cancel(env, number).status_code == 409
        assert reschedule(env, number).status_code == 409
    (message,) = env.sink.messages
    part = next(message.iter_attachments())
    assert part.get_param("method") == "CANCEL"
    env.close()


def test_a_rejected_change_leaves_the_interview_as_it_was(
    tmp_path: Path,
) -> None:
    env = Env(tmp_path)
    with env.client:
        number, _ = sent_interview(env)
        env.sink.messages.clear()
        change = cancel(env, number).json()
        decide(env, change["id"], approve=False)
        assert send(env, change["id"]).status_code == 409
        (found,) = interviews(env)
        assert found["state"] == "scheduled" and found["open_change"] is None
        assert env.sink.messages == []
        # And a new change can be asked for.
        assert cancel(env, number).status_code == 200
    env.close()


@pytest.mark.parametrize(
    ("overrides", "code"),
    [
        ({"minutes": 5}, 422),
        ({"starts_at": "2020-01-01T10:00:00+00:00"}, 422),
        ({"location": "x" * 201}, 422),
        ({"location": "write to anna.k@example.com"}, 422),
    ],
)
def test_a_bad_reschedule_is_refused(
    tmp_path: Path, overrides: dict, code: int
) -> None:
    env = Env(tmp_path)
    with env.client:
        number, _ = sent_interview(env)
        assert reschedule(env, number, **overrides).status_code == code
    env.close()


def test_only_one_change_waits_at_a_time_and_unknown_ones_are_404(
    tmp_path: Path,
) -> None:
    env = Env(tmp_path)
    with env.client:
        number, _ = sent_interview(env)
        assert cancel(env, number).status_code == 200
        second = cancel(env, number)
        assert second.status_code == 409
        assert "already has a change waiting" in second.text
        assert cancel(env, 999).status_code == 404
        assert reschedule(env, 999).status_code == 404
    env.close()


def test_no_interview_response_holds_an_identity_value(tmp_path: Path) -> None:
    env = Env(tmp_path)
    with env.client:
        number, case = sent_interview(env)
        bodies = [env.client.get("/approvals/interviews", headers=AUTH).text]
        moved = reschedule(env, number)
        bodies.append(moved.text)
        decide(env, moved.json()["id"])
        bodies.append(send(env, moved.json()["id"]).text)
        bodies.append(
            env.client.get("/approvals/interviews", headers=AUTH).text
        )
        bodies.append(cancel(env, number).text)
    env.close()
    assert all(json.loads(body) is not None for body in bodies)
    assert not any(identity_cases.remaining(body, case) for body in bodies)
