"""Moving and cancelling a sent invitation: each is a request of its own.

A change is an irreversible action (the candidate gets a new e-mail and
calendar file), so it must wait for an approval and open the identity
through the approval service, like the invitation itself.
"""

from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from src.approval import audit, invitation
from src.approval.log import SCHEMA, ApprovalLog
from src.approval.service import (
    ApprovalError,
    NotFoundError,
    StateError,
)
from src.identity.store import IdentityStore
from tests.test_invitation import KEY, NOW, START, Sink, World, calendar_of

LATER = START + timedelta(days=2)


@pytest.fixture
def world(tmp_path: Path):
    built = World(tmp_path / "id.db")
    yield built
    built.store.close()


def sent_invitation(world: World, sink: Sink, index: int = 0, **kwargs) -> int:
    """Approve and send an invitation; return the interview number."""
    request = world.approved(index, **kwargs)
    invitation.send_invitation(world.service, request.id, sink)
    return request.id


def change(world: World, interview: int, action: str, **kwargs):
    """Open a change request with the clock fixed."""
    return world.service.request_change(
        interview, action, "recruiter", now=NOW, **kwargs
    )


def approve_and_send(world: World, request, sink: Sink) -> None:
    world.service.decide(request.id, "reviewer", True)
    invitation.send_invitation(world.service, request.id, sink)


def test_an_invitation_that_was_not_sent_is_not_an_interview(
    world: World,
) -> None:
    pending = world.approved(0)
    assert world.service.interviews() == []
    with pytest.raises(NotFoundError, match=f"no interview {pending.id}"):
        change(world, pending.id, "cancel")


def test_an_unknown_number_or_a_change_is_not_an_interview(
    world: World,
) -> None:
    sink = Sink()
    number = sent_invitation(world, sink)
    waiting = change(world, number, "cancel")
    for wrong in (999, waiting.id):
        with pytest.raises(NotFoundError, match=f"no interview {wrong}"):
            world.service.interview(wrong)


def test_a_sent_invitation_is_an_interview(world: World) -> None:
    sink = Sink()
    number = sent_invitation(world, sink, location="Room 4")
    (found,) = world.service.interviews()
    assert (found.id, found.state, found.changes) == (number, "scheduled", 0)
    assert found.location == "Room 4" and found.open_change is None
    assert found.starts_at == START.astimezone(UTC).isoformat()


def test_interviews_are_listed_soonest_first(world: World) -> None:
    sink = Sink()
    late = sent_invitation(world, sink, 0)
    early_request = world.service.request(
        world.pseudonyms[1],
        "invitation",
        "agent",
        "first interview",
        START - timedelta(days=1),
        now=NOW,
    )
    world.service.decide(early_request.id, "reviewer", True)
    invitation.send_invitation(world.service, early_request.id, sink)
    assert [i.id for i in world.service.interviews()] == [
        early_request.id,
        late,
    ]


def test_a_reschedule_sends_nothing_until_it_is_approved(
    world: World,
) -> None:
    sink = Sink()
    number = sent_invitation(world, sink)
    sink.messages.clear()
    waiting = change(
        world, number, "reschedule", starts_at=LATER, minutes=30, location="B"
    )
    assert waiting.status == "pending" and waiting.parent_id == number
    with pytest.raises(StateError):
        invitation.send_invitation(world.service, waiting.id, sink)
    assert sink.messages == []
    # The interview still stands as it was, with the change waiting.
    found = world.service.interview(number)
    assert found.starts_at == START.astimezone(UTC).isoformat()
    assert found.open_change is not None and found.open_change.id == waiting.id


def test_a_rejected_reschedule_changes_nothing(world: World) -> None:
    sink = Sink()
    number = sent_invitation(world, sink)
    sink.messages.clear()
    waiting = change(
        world, number, "reschedule", starts_at=LATER, minutes=45, location=""
    )
    world.service.decide(waiting.id, "reviewer", False)
    with pytest.raises(StateError):
        invitation.send_invitation(world.service, waiting.id, sink)
    assert sink.messages == []
    found = world.service.interview(number)
    assert found.open_change is None and found.changes == 0
    # A new change can be asked for after a rejection.
    change(world, number, "cancel")


def test_an_approved_reschedule_updates_the_same_calendar_entry(
    world: World,
) -> None:
    sink = Sink()
    number = sent_invitation(world, sink, location="Room 4")
    first_calendar, _ = calendar_of(sink.messages[0])
    sink.messages.clear()
    moved = change(
        world, number, "reschedule", starts_at=LATER, minutes=30, location="B"
    )
    approve_and_send(world, moved, sink)
    (message,) = sink.messages
    calendar, _ = calendar_of(message)
    (event,) = calendar.walk("VEVENT")
    (first_event,) = first_calendar.walk("VEVENT")
    assert str(calendar["METHOD"]) == "REQUEST"
    assert str(event["UID"]) == str(first_event["UID"])
    assert str(event["UID"]) == f"approval-{number}@citehire.local"
    assert int(first_event["SEQUENCE"]) == 0 and int(event["SEQUENCE"]) == 1
    assert event["DTSTART"].dt == LATER.astimezone(UTC)
    assert event["DTEND"].dt - event["DTSTART"].dt == timedelta(minutes=30)
    assert str(event["LOCATION"]) == "B"
    assert str(event["STATUS"]) == "CONFIRMED"
    assert message["Subject"] == "New time for your first interview"
    found = world.service.interview(number)
    assert found.changes == 1 and found.minutes == 30
    assert found.starts_at == LATER.astimezone(UTC).isoformat()


def test_the_sequence_grows_with_every_change(world: World) -> None:
    sink = Sink()
    number = sent_invitation(world, sink)
    for step, days in enumerate((2, 3), start=1):
        sink.messages.clear()
        request = change(
            world,
            number,
            "reschedule",
            starts_at=START + timedelta(days=days),
            minutes=45,
            location="",
        )
        approve_and_send(world, request, sink)
        (event,) = calendar_of(sink.messages[0])[0].walk("VEVENT")
        assert int(event["SEQUENCE"]) == step


def test_a_cancel_sends_a_cancel_notice_for_the_same_entry(
    world: World,
) -> None:
    sink = Sink()
    number = sent_invitation(world, sink, location="Room 4")
    sink.messages.clear()
    request = change(world, number, "cancel")
    approve_and_send(world, request, sink)
    (message,) = sink.messages
    calendar, _ = calendar_of(message, "CANCEL")
    (event,) = calendar.walk("VEVENT")
    assert str(calendar["METHOD"]) == "CANCEL"
    assert str(event["STATUS"]) == "CANCELLED"
    assert str(event["UID"]) == f"approval-{number}@citehire.local"
    assert int(event["SEQUENCE"]) == 1
    assert event["DTSTART"].dt == START.astimezone(UTC)
    assert message["Subject"] == "Your first interview is cancelled"
    assert "cancel" in message.get_body(("plain",)).get_content()
    found = world.service.interview(number)
    assert found.state == "cancelled" and found.changes == 1
    with pytest.raises(StateError, match="is cancelled"):
        change(world, number, "cancel")
    with pytest.raises(StateError, match="is cancelled"):
        change(
            world,
            number,
            "reschedule",
            starts_at=LATER,
            minutes=45,
            location="",
        )


def test_update_and_cancel_use_the_invite_language(
    world: World,
) -> None:
    sink = Sink()
    number = sent_invitation(world, sink, language="tr")
    sink.messages.clear()
    request = change(
        world, number, "reschedule", starts_at=LATER, minutes=45, location=""
    )
    approve_and_send(world, request, sink)
    assert sink.messages[0]["Subject"] == "ilk görüşme için yeni zaman"
    sink.messages.clear()
    approve_and_send(world, change(world, number, "cancel"), sink)
    assert sink.messages[0]["Subject"] == "ilk görüşme iptal edildi"


def test_only_one_change_can_wait_at_a_time(world: World) -> None:
    sink = Sink()
    number = sent_invitation(world, sink)
    change(world, number, "cancel")
    with pytest.raises(StateError, match="already has a change waiting"):
        change(world, number, "cancel")


@pytest.mark.parametrize(
    ("kwargs", "message"),
    [
        ({}, "needs starts_at, minutes and location"),
        (
            {"starts_at": START, "minutes": 60, "location": ""},
            "nothing would change",
        ),
        (
            {
                "starts_at": datetime(2036, 11, 2, 9, 0, tzinfo=UTC),
                "minutes": 45,
                "location": "",
            },
            "starts_at is in the past",
        ),
        (
            {"starts_at": LATER, "minutes": 5, "location": ""},
            "minutes must be from",
        ),
        (
            {"starts_at": LATER, "minutes": 45, "location": "x" * 121},
            "location is longer",
        ),
        (
            {
                "starts_at": LATER,
                "minutes": 45,
                "location": "write to anna.k@example.com",
            },
            "looks like it holds identity",
        ),
    ],
)
def test_a_reschedule_that_makes_no_sense_is_refused(
    world: World, kwargs: dict, message: str
) -> None:
    number = sent_invitation(world, Sink())
    with pytest.raises(ApprovalError, match=message):
        change(world, number, "reschedule", **kwargs)


def test_an_interview_that_has_started_cannot_be_cancelled(
    world: World,
) -> None:
    number = sent_invitation(world, Sink())
    after = START + timedelta(hours=1)
    with pytest.raises(StateError, match="has already started"):
        world.service.request_change(number, "cancel", "recruiter", now=after)


def test_a_change_cannot_be_asked_for_with_the_plain_request(
    world: World,
) -> None:
    number = sent_invitation(world, Sink())
    with pytest.raises(ApprovalError, match="use request_change"):
        world.service.request(
            world.pseudonyms[0], "cancel", "x", "first interview", LATER
        )
    with pytest.raises(ApprovalError, match="unknown action"):
        world.service.request_change(number, "delete", "x")


def test_every_change_opens_the_identity_under_an_approval(
    world: World,
) -> None:
    sink = Sink()
    number = sent_invitation(world, sink)
    approve_and_send(
        world,
        change(
            world,
            number,
            "reschedule",
            starts_at=LATER,
            minutes=45,
            location="",
        ),
        sink,
    )
    approve_and_send(world, change(world, number, "cancel"), sink)
    report = audit.audit(world.store)
    assert report.requests == 3 and report.carried_out == 3
    assert report.openings == 3
    assert report.unapproved == 0 and report.violations == []


def test_a_store_made_before_changes_existed_gains_the_column(
    tmp_path: Path,
) -> None:
    store = IdentityStore(tmp_path / "old.db", KEY)
    old_schema = SCHEMA.replace(", parent_id INTEGER", "")
    with store.lock:
        store.connection.execute(old_schema)
        store.connection.execute(
            "INSERT INTO approval (pseudonym, action, requested_by, reason, "
            "requested_at, status, starts_at, minutes, location, language) "
            "VALUES ('C-1', 'invitation', 'x', 'first interview', 1.0, "
            "'pending', '2030-01-01T10:00:00+00:00', 45, '', 'en')"
        )
        store.connection.commit()
    log = ApprovalLog(store)
    (row,) = log.all()
    assert row.parent_id is None and row.pseudonym == "C-1"
    store.close()


def summary_of(message, method: str = "REQUEST") -> str:
    (event,) = calendar_of(message, method)[0].walk("VEVENT")
    return str(event["SUMMARY"])


def test_the_event_title_is_the_same_in_all_three_mails(
    world: World,
) -> None:
    sink = Sink()
    number = sent_invitation(world, sink)
    moved = change(
        world,
        number,
        "reschedule",
        starts_at=LATER,
        minutes=30,
        location="Room 5",
    )
    approve_and_send(world, moved, sink)
    approve_and_send(world, change(world, number, "cancel"), sink)
    invite, move, cancel = sink.messages
    titles = [
        summary_of(invite),
        summary_of(move),
        summary_of(cancel, "CANCEL"),
    ]
    assert titles == ["First interview"] * 3


def test_the_mail_subject_stays_the_subject(world: World) -> None:
    sink = Sink()
    sent_invitation(world, sink)
    assert sink.messages[0]["Subject"] == "Invitation to a first interview"


def test_the_title_holds_no_name_of_the_candidate(world: World) -> None:
    sink = Sink()
    sent_invitation(world, sink)
    name = world.cases[0].first
    assert name not in summary_of(sink.messages[0])


def test_a_turkish_title_keeps_the_dotted_capital(world: World) -> None:
    sink = Sink()
    sent_invitation(world, sink, language="tr")
    assert summary_of(sink.messages[0]) == "İlk görüşme"
    other = Sink()
    sent_invitation(
        world, other, 1, language="tr", reason="technical interview"
    )
    assert summary_of(other.messages[0]) == "Teknik görüşme"


def test_an_erased_candidate_has_no_interview(world: World) -> None:
    """Erasing the identity cancels the interview and its name.

    The meeting will not take place and nobody can be told of a change,
    so it leaves the calendar, gives no name and takes no change.
    """
    sink = Sink()
    number = sent_invitation(world, sink)
    world.service.erase_candidate(world.pseudonyms[0], "reviewer")
    (found,) = world.service.interviews()
    assert found.state == "cancelled"
    assert world.service.interview(number).state == "cancelled"
    assert world.service.shown_names("recruiter") == []
    with pytest.raises(StateError, match="is cancelled"):
        change(world, number, "cancel")


def test_a_cv_erasure_keeps_the_interview(world: World) -> None:
    """Erasing the CV alone keeps the identity, so the meeting stands."""
    sink = Sink()
    sent_invitation(world, sink)
    world.service.erase_candidate(
        world.pseudonyms[0], "reviewer", identity=False
    )
    (found,) = world.service.interviews()
    assert found.state == "scheduled"


def test_a_send_after_erasure_closes_the_request(world: World) -> None:
    """A change approved for a candidate erased since is closed at send.

    It could never be carried out: the send is refused and the request
    no longer waits in the queue (the erasure closes only those that
    were open when it ran).
    """
    sink = Sink()
    number = sent_invitation(world, sink)
    waiting = change(world, number, "cancel")
    world.service.decide(waiting.id, "reviewer", True)
    world.store.erase(world.pseudonyms[0], "reviewer", "cv and identity")
    with pytest.raises(StateError, match="no longer exists"):
        invitation.send_invitation(world.service, waiting.id, sink)
    closed = world.service.get(waiting.id)
    assert closed.status == "rejected"
    assert closed.note == "the candidate was erased"
    assert len(sink.messages) == 1
