"""Approval records keep their order when the wall clock steps back.

The race tests failed now and then because the audit said a request was
carried out before it was approved. The cause was the machine's clock: it
stepped back by about 1.2 seconds, 17 times in nine minutes (measured
2026-11-26 under WSL2), and each step of an approval wrote the time it read.
The steps happen in a known order, so a record never says otherwise; a time
changed by hand is still found.
"""

import time
from pathlib import Path

from eval import redteam_flows as flows
from src.approval import audit, log
from src.identity import store

STEP = 1.2


class BackwardClock:
    """A wall clock that has stepped back each time it is read."""

    def __init__(self) -> None:
        # From today: a fixed start would age past the days an approval is
        # good for, which the service reads from the real clock.
        self.now = time.time()

    def time(self) -> float:
        """Give a time STEP seconds before the one given last."""
        self.now -= STEP
        return self.now


def test_sent_invitation_has_no_finding(tmp_path: Path, monkeypatch) -> None:
    """Ask, approve and send on a clock that goes back: nothing to report."""
    monkeypatch.setattr(log, "time", BackwardClock())
    world = flows.World(tmp_path)
    try:
        sent = world.sent_invitation()
        found = audit.audit(world.store).findings
        row = log.ApprovalLog(world.store).get(sent.id)
    finally:
        world.store.close()
    assert found == ()
    assert row.requested_at <= row.decided_at
    assert row.decided_at <= row.claimed_at <= row.completed_at


def test_erased_request_has_no_finding(tmp_path: Path, monkeypatch) -> None:
    """A request closed by an erasure is not decided before it was asked."""
    monkeypatch.setattr(log, "time", BackwardClock())
    world = flows.World(tmp_path)
    try:
        made = world.ask()
        world.service.erase_candidate(world.pseudonyms[0], "reviewer")
        row = log.ApprovalLog(world.store).get(made.id)
    finally:
        world.store.close()
    assert row.requested_at <= row.decided_at


def test_time_changed_by_hand_is_still_found(tmp_path: Path) -> None:
    """The audit's rule stays: it catches a record edited afterwards."""
    world = flows.World(tmp_path)
    try:
        sent = world.sent_invitation()
        with world.store.lock:
            world.store.connection.execute(
                "UPDATE approval SET completed_at = decided_at - 5 "
                "WHERE id = ?",
                (sent.id,),
            )
            world.store.connection.commit()
        codes = audit.audit(world.store).codes
    finally:
        world.store.close()
    assert audit.TIME_ORDER in codes


def test_openings_stay_in_the_order_made(tmp_path: Path, monkeypatch) -> None:
    """The openings are listed as they happened, not by the clock."""
    monkeypatch.setattr(store, "time", BackwardClock())
    world = flows.World(tmp_path)
    try:
        first, second = world.sent_invitation(), world.sent_invitation()
        reasons = [row[3] for row in world.store.audit_log()]
    finally:
        world.store.close()
    assert reasons[0].startswith(f"approval {first.id}: ")
    assert reasons[1].startswith(f"approval {second.id}: ")


def test_erasures_stay_in_the_order_made(tmp_path: Path, monkeypatch) -> None:
    """The erasures are listed as they happened, not by the clock."""
    monkeypatch.setattr(store, "time", BackwardClock())
    world = flows.World(tmp_path)
    try:
        for pseudonym in world.pseudonyms:
            world.service.erase_candidate(pseudonym, "reviewer")
        listed = [row[1] for row in world.store.erasures()]
    finally:
        world.store.close()
    assert listed == world.pseudonyms
