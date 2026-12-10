"""Tests for editing an invitation that waits for a decision."""

from datetime import datetime, timedelta
from pathlib import Path

import pytest

from eval import identity_cases
from src.approval import audit
from src.approval.service import (
    ApprovalError,
    NotFoundError,
    StateError,
    replaced_by,
)
from tests.test_api_m2 import AUTH, START, Env, invite
from tests.test_approval import NOW, Capture, Fixture


@pytest.fixture
def fx(tmp_path: Path):
    fixture = Fixture(tmp_path / "id.db")
    yield fixture
    fixture.store.close()


def revise(fx, request_id: int, **kwargs):
    """Edit a request as the recruiter, at the tests' clock."""
    kwargs.setdefault("starts_at", fx.slot())
    kwargs.setdefault("minutes", 90)
    return fx.service.revise(request_id, "recruiter", now=NOW, **kwargs)


def test_an_edit_makes_a_new_request_in_its_place(fx) -> None:
    """The new request waits with the new values and keeps the rest."""
    old = fx.asked()
    made = revise(fx, old.id, minutes=90, location="Room 7")
    assert made.id != old.id
    assert made.status == "pending"
    assert (made.minutes, made.location) == (90, "Room 7")
    assert (made.pseudonym, made.reason, made.language) == (
        old.pseudonym,
        old.reason,
        old.language,
    )
    assert made.requested_by == "recruiter"
    assert [r.id for r in fx.service.log.pending()] == [made.id]


def test_the_old_request_is_closed_not_rewritten(fx) -> None:
    """What an approver may have read stays; a note names the new one."""
    old = fx.asked()
    made = revise(fx, old.id)
    closed = fx.service.get(old.id)
    assert closed.status == "rejected"
    assert closed.decided_by == "recruiter"
    assert closed.note == f"edited: see request {made.id}"
    assert (closed.starts_at, closed.minutes) == (old.starts_at, old.minutes)


def test_an_edit_may_keep_its_own_time(fx) -> None:
    """Only the length changes: the old request does not block itself."""
    old = fx.asked()
    when = fx.service.get(old.id).starts_at
    made = revise(
        fx, old.id, starts_at=datetime.fromisoformat(when), minutes=60
    )
    assert made.starts_at == when
    assert made.minutes == 60


def test_an_edit_is_checked_like_a_new_request(fx) -> None:
    """A length out of range or a past time is refused, nothing changes."""
    old = fx.asked()
    with pytest.raises(ApprovalError, match="minutes"):
        revise(fx, old.id, minutes=5)
    with pytest.raises(ApprovalError, match="past"):
        revise(fx, old.id, starts_at=NOW - timedelta(days=1))
    assert fx.service.get(old.id).status == "pending"
    steps = [row[1] for row in fx.service.log.refusals()]
    assert steps == ["revise", "revise"]


def test_a_decided_request_cannot_be_edited(fx) -> None:
    """An approved or rejected request is refused, and so is a sent one."""
    approved = fx.asked()
    fx.service.decide(approved.id, "manager", True)
    with pytest.raises(StateError, match="approved"):
        revise(fx, approved.id)
    fx.service.carry_out(approved.id, Capture(), now=NOW)
    with pytest.raises(StateError):
        revise(fx, approved.id)
    with pytest.raises(NotFoundError):
        revise(fx, 999)


def test_a_change_of_an_interview_is_not_edited_here(fx) -> None:
    """A move waits on its own path: only an invitation is edited."""
    sent = fx.asked()
    fx.service.decide(sent.id, "manager", True)
    fx.service.carry_out(sent.id, Capture(), now=NOW)
    move = fx.service.request_change(
        sent.id, "reschedule", "recruiter", fx.slot(), 45, "", now=NOW
    )
    with pytest.raises(StateError, match="not an invitation"):
        revise(fx, move.id)


def test_the_audit_passes_after_an_edit(fx) -> None:
    """The closed request and the approved new one break no audit rule."""
    made = revise(fx, fx.asked().id)
    fx.service.decide(made.id, "manager", True)
    fx.service.carry_out(made.id, Capture(), now=NOW)
    assert audit.audit(fx.store).violations == []


def test_the_api_lets_the_recruiter_edit_only(tmp_path: Path) -> None:
    """The route answers the new request; the manager's role is refused."""
    env = Env(tmp_path)
    case = identity_cases.make_case("classic", identity_cases.SEED)
    with env.client:
        pseudonym = env.client.post("/cvs", json={"text": case.text}).json()[
            "pseudonym"
        ]
        number = invite(env, pseudonym).json()["id"]
        path = f"/approvals/{number}/revise"
        body = {"starts_at": START, "minutes": 90, "location": "Room 4"}
        refused = env.client.post(
            path, json={**body, "requested_by": "manager"}, headers=AUTH
        )
        assert refused.status_code == 403
        made = env.client.post(path, json=body, headers=AUTH)
        assert made.status_code == 200
        assert made.json()["minutes"] == 90
        assert made.json()["status"] == "pending"
        closed = env.client.get(f"/approvals/{number}", headers=AUTH).json()
        assert closed["replaced_by"] == made.json()["id"]
        again = env.client.post(path, json=body, headers=AUTH)
        assert again.status_code == 409
    env.close()


def test_an_edited_request_names_the_one_in_its_place(fx) -> None:
    """The closed request leads to the new one; a manager's no does not."""
    old = fx.asked()
    made = revise(fx, old.id)
    assert replaced_by(fx.service.get(old.id)) == made.id
    assert replaced_by(made) is None
    other = fx.asked()
    fx.service.decide(other.id, "manager", False, "edited: see request 1")
    assert replaced_by(fx.service.get(other.id)) is None
