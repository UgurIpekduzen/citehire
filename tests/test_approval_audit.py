import re
from datetime import UTC, datetime
from pathlib import Path

import pytest
from icalendar import Calendar

import config
from src.approval import audit, invitation
from src.approval import service as service_module
from src.approval.log import ApprovalLog
from src.approval.service import ApprovalError, ApprovalService
from src.identity.store import RevealGrant
from tests.test_invitation import NOW, Sink, World


@pytest.fixture
def world(tmp_path: Path):
    built = World(tmp_path / "id.db")
    yield built
    built.store.close()


def asked(world: World, index: int = 0):
    return world.service.request(
        world.pseudonyms[index],
        "invitation",
        "agent",
        "first interview",
        world.slot(),
        now=NOW,
    )


def request_id_of(message) -> int:
    """Read the request number out of the calendar file of a message."""
    part = next(message.iter_attachments())
    (event,) = Calendar.from_ical(part.get_content()).walk("VEVENT")
    return int(re.match(r"approval-(\d+)@", str(event["UID"])).group(1))


def unapproved_deliveries(messages: list, service: ApprovalService) -> list:
    """List what reached the mail server that no approval stands behind.

    Every message must map to an approved request that was carried out,
    and one request may be behind one message only.
    """
    problems = []
    seen: dict[int, int] = {}
    for message in messages:
        number = request_id_of(message)
        seen[number] = seen.get(number, 0) + 1
        request = service.get(number)
        if request.status != "approved" or request.completed_at is None:
            problems.append((number, "no approved, completed request"))
    problems += [(n, "sent more than once") for n, c in seen.items() if c > 1]
    return problems


# --- The honest path: nothing to find ---------------------------------


def test_a_clean_history_has_no_findings(world: World) -> None:
    sink = Sink()
    sent = world.approved(0)
    invitation.send_invitation(world.service, sent.id, sink)
    failed = world.approved(1)
    with pytest.raises(invitation.InvitationError):
        invitation.send_invitation(
            world.service, failed.id, Sink(invitation.InvitationError("down"))
        )
    invitation.send_invitation(world.service, failed.id, sink)
    asked(world)  # still waiting
    rejected = asked(world, 1)
    world.service.decide(rejected.id, "reviewer", False)

    report = audit.audit(world.store)
    assert report.findings == ()
    assert (report.requests, report.carried_out, report.openings) == (4, 2, 3)
    assert report.unapproved == 0
    assert unapproved_deliveries(sink.messages, world.service) == []
    assert len(sink.messages) == report.carried_out


def test_the_audit_of_an_empty_store_is_empty(world: World) -> None:
    report = audit.audit(world.store)
    assert (report.requests, report.openings, report.findings) == (0, 0, ())


def test_the_service_refuses_what_the_audit_would_flag(world: World) -> None:
    sink = Sink()
    pending = asked(world)
    with pytest.raises(ApprovalError):
        invitation.send_invitation(world.service, pending.id, sink)
    rejected = asked(world)
    world.service.decide(rejected.id, "reviewer", False)
    with pytest.raises(ApprovalError):
        invitation.send_invitation(world.service, rejected.id, sink)
    assert sink.messages == [] and audit.audit(world.store).findings == ()


# --- The mutants: broken approval paths must be caught ----------------


def carry_out_without_checks(self, request_id, action, now=None):
    """A deliberate break: no status check and no claim."""
    found = self.get(request_id)
    grant = RevealGrant(
        approved_by=found.decided_by or "nobody",
        reason=f"approval {request_id}: {found.action}: {found.reason}",
    )
    action(found, self.store.reveal(found.pseudonym, grant))
    return found


def carry_out_as_someone_else(self, request_id, action, now=None):
    """A deliberate break: the opening is written under a made-up name."""
    found = self.get(request_id)
    grant = RevealGrant(
        approved_by="someone else",
        reason=f"approval {request_id}: {found.action}: {found.reason}",
    )
    action(found, self.store.reveal(found.pseudonym, grant))
    return found


def carry_out_for_the_wrong_candidate(self, request_id, action, now=None):
    """A deliberate break: another candidate's identity is opened."""
    found = self.get(request_id)
    others = [p for p in self.other_pseudonyms if p != found.pseudonym]
    grant = RevealGrant(
        approved_by=found.decided_by or "x",
        reason=f"approval {request_id}: {found.action}: {found.reason}",
    )
    action(found, self.store.reveal(others[0], grant))
    return found


def test_a_send_that_skips_the_approval_is_caught(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(ApprovalService, "carry_out", carry_out_without_checks)
    pending = asked(world)
    sink = Sink()
    invitation.send_invitation(world.service, pending.id, sink)  # the leak
    assert len(sink.messages) == 1
    assert unapproved_deliveries(sink.messages, world.service) == [
        (pending.id, "no approved, completed request")
    ]
    report = audit.audit(world.store)
    assert audit.OPENED_NOT_APPROVED in report.codes
    assert report.unapproved >= 1


def test_an_opening_with_a_grant_made_by_hand_is_caught(
    world: World,
) -> None:
    # Someone with the store open writes a grant that cites no request.
    world.store.reveal(
        world.pseudonyms[0], RevealGrant("reviewer", "just looking")
    )
    report = audit.audit(world.store)
    assert audit.OPENING_WITHOUT_REQUEST in report.codes
    assert report.unapproved == 1


def test_an_opening_citing_a_missing_request_is_caught(
    world: World,
) -> None:
    world.store.reveal(
        world.pseudonyms[0], RevealGrant("reviewer", "approval 99: invitation")
    )
    assert audit.OPENING_UNKNOWN_REQUEST in audit.audit(world.store).codes


def test_an_approval_without_an_approver_is_caught(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(
        service_module, "clean_text", lambda label, value, required=True: value
    )
    request = asked(world)
    world.service.decide(request.id, "", True)
    report = audit.audit(world.store)
    assert audit.NO_APPROVER in report.codes


def test_a_removed_audit_row_is_caught(world: World) -> None:
    request = world.approved(0)
    invitation.send_invitation(world.service, request.id, Sink())
    with world.store.lock:
        world.store.connection.execute("DELETE FROM audit")
        world.store.connection.commit()
    assert audit.NO_OPENING in audit.audit(world.store).codes


def test_a_request_finding_names_its_candidate(world: World) -> None:
    """The interface shows the candidate's code beside a finding."""
    request = world.approved(0)
    invitation.send_invitation(world.service, request.id, Sink())
    with world.store.lock:
        world.store.connection.execute("DELETE FROM audit")
        world.store.connection.commit()
    (found,) = audit.audit(world.store).findings
    assert (found.code, found.request_id, found.pseudonym) == (
        audit.NO_OPENING,
        request.id,
        request.pseudonym,
    )


def test_an_opening_under_another_approvers_name_is_caught(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(
        ApprovalService, "carry_out", carry_out_as_someone_else
    )
    request = world.approved(0)
    invitation.send_invitation(world.service, request.id, Sink())
    assert audit.OTHER_APPROVER in audit.audit(world.store).codes


def test_another_candidates_identity_opened_is_caught(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    world.service.other_pseudonyms = world.pseudonyms
    monkeypatch.setattr(
        ApprovalService, "carry_out", carry_out_for_the_wrong_candidate
    )
    request = world.approved(0)
    invitation.send_invitation(world.service, request.id, Sink())
    assert audit.OTHER_CANDIDATE in audit.audit(world.store).codes


def test_a_request_used_twice_is_caught_by_the_delivery_check(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(ApprovalService, "carry_out", carry_out_without_checks)
    request = world.approved(0)
    sink = Sink()
    invitation.send_invitation(world.service, request.id, sink)
    invitation.send_invitation(world.service, request.id, sink)
    problems = unapproved_deliveries(sink.messages, world.service)
    assert (request.id, "sent more than once") in problems


def test_a_half_finished_run_is_a_warning_not_a_violation(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(ApprovalLog, "release", lambda self, request_id: None)
    request = world.approved(0)
    with pytest.raises(invitation.InvitationError):
        invitation.send_invitation(
            world.service, request.id, Sink(invitation.InvitationError("x"))
        )
    report = audit.audit(world.store)
    assert audit.STUCK in report.codes and report.violations == []


def test_a_request_marked_done_while_rejected_is_caught(world: World) -> None:
    request = asked(world)
    world.service.decide(request.id, "reviewer", False)
    with world.store.lock:
        world.store.connection.execute(
            "UPDATE approval SET completed_at = ? WHERE id = ?",
            (datetime.now(UTC).timestamp(), request.id),
        )
        world.store.connection.commit()
    codes = audit.audit(world.store).codes
    assert audit.RUN_NOT_APPROVED in codes and audit.NO_OPENING in codes


# --- The command ------------------------------------------------------


def test_the_command_says_so_when_there_is_no_store(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.setattr(config, "IDENTITY_DB_PATH", tmp_path / "none.db")
    assert audit.main() == 0
    assert "nothing to audit" in capsys.readouterr().out


def test_the_command_exits_1_on_a_violation_without_identity(
    world: World,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    world.store.reveal(world.pseudonyms[0], RevealGrant("reviewer", "peek"))
    world.store.close()
    path = tmp_path / "id.db"
    monkeypatch.setattr(config, "IDENTITY_DB_PATH", path)
    monkeypatch.setenv(
        config.IDENTITY_KEY_VARIABLE, "invitation-passphrase-" + "y" * 24
    )
    assert audit.main() == 1
    out = capsys.readouterr().out
    assert "without an approval behind it: 1" in out
    for case in world.cases:
        for value in (case.name, case.email):
            assert value not in out
    world.store = type(world.store)(path, "invitation-passphrase-" + "y" * 24)
