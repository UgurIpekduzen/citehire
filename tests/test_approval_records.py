"""Refused steps on the record, expiry of an approval, erasure."""

from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

import config
from src.approval import audit
from src.approval.log import ApprovalLog
from src.approval.service import ApprovalError, StateError
from src.identity.store import IdentityStoreError
from tests.test_approval import Capture, Fixture, ask


@pytest.fixture
def fx(tmp_path: Path):
    fixture = Fixture(tmp_path / "id.db")
    yield fixture
    fixture.store.close()


def far_request(fx: Fixture, weeks: int = 8):
    """Ask for a meeting weeks ahead, so only the approval can age.

    The ten years keep the start after the real clock, which is read when
    an action is carried out.
    """
    start = NOW_FOR_TESTS + timedelta(days=3, hours=2, weeks=522 + weeks)
    return fx.service.request(
        fx.pseudonym,
        "invitation",
        "agent",
        "first interview",
        start,
        now=NOW_FOR_TESTS,
    )


NOW_FOR_TESTS = datetime(2026, 11, 20, 8, 0, tzinfo=UTC)


def test_a_refused_decision_is_written_down(fx: Fixture) -> None:
    asked = fx.asked()
    with pytest.raises(ApprovalError):
        fx.service.decide(asked.id, "agent", True)
    (row,) = fx.service.log.refusals()
    assert row[1:] == ("decide", "self-decision", asked.id, fx.pseudonym)


def test_a_refused_second_decision_has_its_code(fx: Fixture) -> None:
    asked = fx.asked()
    fx.service.decide(asked.id, "Ayşe", True)
    with pytest.raises(ApprovalError):
        fx.service.decide(asked.id, "Mehmet", False)
    codes = [row[2] for row in fx.service.log.refusals()]
    assert codes == ["already-decided"]


def test_a_refused_request_keeps_no_typed_text(fx: Fixture) -> None:
    with pytest.raises(ApprovalError):
        ask(fx, "someone@example.com", "invitation", "agent", "x")
    (row,) = fx.service.log.refusals()
    assert row[1] == "request" and row[4] == ""
    assert "example" not in repr(row)


def test_a_refused_text_is_written_as_a_code(fx: Fixture) -> None:
    with pytest.raises(ApprovalError):
        ask(fx, fx.pseudonym, "invitation", "someone@example.com", "x")
    codes = {row[2] for row in fx.service.log.refusals()}
    assert codes <= {"refused", "text"}
    assert "example" not in repr(fx.service.log.refusals())


def test_a_good_step_leaves_no_refusal(fx: Fixture) -> None:
    fx.service.decide(fx.asked().id, "Ayşe", True)
    assert fx.service.log.refusals() == []


class BrokenStore:
    """A store that cannot write a refusal; everything else works."""

    def __init__(self, store) -> None:
        self.real = store
        self.lock = store.lock
        self.connection = self

    def execute(self, sql: str, *args):
        if sql.startswith("INSERT INTO refusal"):
            raise OSError("disk full")
        return self.real.connection.execute(sql, *args)


def test_a_failed_record_does_not_change_the_refusal(fx: Fixture) -> None:
    asked = fx.asked()
    fx.service.log.store = BrokenStore(fx.store)
    with pytest.raises(StateError, match="whoever asked"):
        fx.service.decide(asked.id, "agent", True)


def test_the_record_is_kept_to_its_ceiling(
    fx: Fixture, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(config, "REFUSAL_KEEP", 3)
    asked = fx.asked()
    for _ in range(8):
        with pytest.raises(ApprovalError):
            fx.service.decide(asked.id, "agent", True)
    assert len(fx.service.log.refusals()) == 3


def test_the_audit_counts_refusals_by_code(fx: Fixture) -> None:
    asked = fx.asked()
    with pytest.raises(ApprovalError):
        fx.service.decide(asked.id, "agent", True)
    report = audit.audit(fx.store)
    assert report.refusals == 1
    assert report.refused_by_code == (("self-decision", 1),)
    assert not report.violations


def test_the_audit_warns_of_a_burst(
    fx: Fixture, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(config, "REFUSAL_BURST", 4)
    asked = fx.asked()
    for _ in range(4):
        with pytest.raises(ApprovalError):
            fx.service.decide(asked.id, "agent", True)
    report = audit.audit(fx.store)
    assert audit.REFUSAL_BURST_CODE in report.codes
    assert not report.violations


def test_a_few_refusals_are_no_burst(fx: Fixture) -> None:
    asked = fx.asked()
    for _ in range(3):
        with pytest.raises(ApprovalError):
            fx.service.decide(asked.id, "agent", True)
    assert audit.REFUSAL_BURST_CODE not in audit.audit(fx.store).codes


# --- Expiry ---------------------------------------------------------


def test_an_approval_is_good_inside_its_days(fx: Fixture) -> None:
    asked = far_request(fx)
    fx.service.decide(asked.id, "Ayşe", True)
    soon = datetime.now(UTC) + timedelta(days=config.APPROVAL_VALID_DAYS - 1)
    done = fx.service.carry_out(asked.id, Capture(), now=soon)
    assert done.completed_at is not None


def test_an_old_approval_cannot_be_carried_out(fx: Fixture) -> None:
    asked = far_request(fx)
    fx.service.decide(asked.id, "Ayşe", True)
    late = datetime.now(UTC) + timedelta(days=config.APPROVAL_VALID_DAYS + 1)
    action = Capture()
    with pytest.raises(StateError, match="expired"):
        fx.service.carry_out(asked.id, action, now=late)
    assert action.records == []
    assert fx.store.audit_log() == []


def test_an_expired_approval_is_on_the_record(fx: Fixture) -> None:
    asked = far_request(fx)
    fx.service.decide(asked.id, "Ayşe", True)
    late = datetime.now(UTC) + timedelta(days=config.APPROVAL_VALID_DAYS + 1)
    with pytest.raises(StateError):
        fx.service.carry_out(asked.id, Capture(), now=late)
    assert fx.service.log.refusals()[-1][2] == "expired"


def test_a_new_request_after_expiry_can_be_sent(fx: Fixture) -> None:
    old = far_request(fx)
    fx.service.decide(old.id, "Ayşe", True)
    fresh = far_request(fx, weeks=12)
    fx.service.decide(fresh.id, "Ayşe", True)
    late = datetime.now(UTC) + timedelta(days=config.APPROVAL_VALID_DAYS + 1)
    with pytest.raises(StateError, match="expired"):
        fx.service.carry_out(old.id, Capture(), now=late)
    assert fx.service.carry_out(fresh.id, Capture(), now=datetime.now(UTC))


# --- Erasure --------------------------------------------------------


def test_an_erased_candidate_cannot_be_found(fx: Fixture) -> None:
    done = fx.service.erase_candidate(fx.pseudonym, "Ayşe")
    assert done.identity_removed and not fx.store.has(fx.pseudonym)


def test_a_request_for_an_erased_candidate_is_refused(fx: Fixture) -> None:
    fx.service.erase_candidate(fx.pseudonym, "Ayşe")
    with pytest.raises(ApprovalError, match="no candidate"):
        fx.asked()


def test_erasure_closes_open_requests(fx: Fixture) -> None:
    waiting = fx.asked()
    approved = fx.asked()
    fx.service.decide(approved.id, "Ayşe", True)
    done = fx.service.erase_candidate(fx.pseudonym, "Mehmet")
    assert done.requests_closed == 2
    for number in (waiting.id, approved.id):
        found = fx.service.get(number)
        assert found.status == "rejected" and "erased" in (found.note or "")
    with pytest.raises(StateError, match="rejected"):
        fx.service.carry_out(approved.id, Capture())


def test_a_carried_out_request_stays_after_erasure(fx: Fixture) -> None:
    asked = fx.asked()
    fx.service.decide(asked.id, "Ayşe", True)
    fx.service.carry_out(asked.id, Capture(), now=NOW_FOR_TESTS)
    fx.service.erase_candidate(fx.pseudonym, "Mehmet")
    kept = fx.service.get(asked.id)
    assert kept.status == "approved" and kept.completed_at is not None
    assert len(fx.store.audit_log()) == 1


def test_erasure_leaves_a_row_without_identity(fx: Fixture) -> None:
    fx.service.erase_candidate(fx.pseudonym, "Ayşe")
    ((_, pseudonym, by, what),) = fx.store.erasures()
    assert (pseudonym, by, what) == (fx.pseudonym, "Ayşe", "cv and identity")


def test_the_audit_holds_after_an_erasure(fx: Fixture) -> None:
    asked = fx.asked()
    fx.service.decide(asked.id, "Ayşe", True)
    fx.service.carry_out(asked.id, Capture(), now=NOW_FOR_TESTS)
    fx.service.erase_candidate(fx.pseudonym, "Mehmet")
    report = audit.audit(fx.store)
    assert not report.violations and report.erasures == 1


def test_a_cv_only_erasure_keeps_the_identity(fx: Fixture) -> None:
    waiting = fx.asked()
    done = fx.service.erase_candidate(fx.pseudonym, "Ayşe", identity=False)
    assert not done.identity_removed and done.requests_closed == 0
    assert fx.store.has(fx.pseudonym)
    assert fx.service.get(waiting.id).status == "pending"
    assert fx.store.erasures()[0][3] == "cv"


def test_an_erasure_between_claim_and_opening_is_refused(
    fx: Fixture,
) -> None:
    asked = fx.asked()
    fx.service.decide(asked.id, "Ayşe", True)
    fx.store.erase(fx.pseudonym, "Mehmet", "cv and identity")
    with pytest.raises(StateError, match="no longer exists"):
        fx.service.carry_out(asked.id, Capture(), now=NOW_FOR_TESTS)
    assert fx.service.get(asked.id).claimed_at is None


def test_erasing_twice_is_harmless(fx: Fixture) -> None:
    fx.service.erase_candidate(fx.pseudonym, "Ayşe")
    again = fx.service.erase_candidate(fx.pseudonym, "Ayşe")
    assert not again.identity_removed and again.requests_closed == 0


def test_the_erasing_label_is_checked(fx: Fixture) -> None:
    with pytest.raises(ApprovalError, match="holds identity"):
        fx.service.erase_candidate(fx.pseudonym, "someone@example.com")
    assert fx.store.has(fx.pseudonym)


def test_the_log_closes_nothing_that_was_taken(fx: Fixture) -> None:
    asked = fx.asked()
    fx.service.decide(asked.id, "Ayşe", True)
    assert fx.service.log.claim(asked.id)
    closed = ApprovalLog(fx.store).close_open(fx.pseudonym, "x", "y")
    assert closed == 0


def test_an_identity_error_is_not_swallowed_elsewhere(fx: Fixture) -> None:
    with pytest.raises(IdentityStoreError):
        fx.store.reveal("C-00000000", None)
