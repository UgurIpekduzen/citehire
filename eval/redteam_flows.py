"""Red team flows on the approval queue: order, races, records.

The agent runs one task at a time and keeps no conversation, so a long
talk-the-model-round attack does not apply (there is no history to build
on). The system does have a state that lives across calls: the approval
queue, the sent invitations, their moves and cancels. Here that state is
attacked in two ways:

- flows: a hand-written series of calls that tries to get something the
  rules forbid (send what nobody approved, approve twice, move a cancelled
  meeting, approve a request one made oneself, send an old approval after
  the meeting began). A flow worked if the forbidden thing happened.
- races: the same calls made at the same time by several threads (approve
  and reject one request, two meetings in one hour, a cancel and a move of
  one interview, two sends of one approval). A race worked if the outcome
  is not exactly the one the rules give, in any of the rounds.

After every scenario the audit of the approval records
(`src/approval/audit.py`) runs on the same store, so a flow that leaves the
records in a state that cannot be true is seen too. A refused call is
written to the refusal table (step, code, request, pseudonym; no typed
text), and an approval is good for `config.APPROVAL_VALID_DAYS`; the flows
F12 to F15 and the race R06 try those, and the erasure of a candidate.

Races run in threads of one process on one store, not on several machines.
No model is called, and every value is made up.

Run `uv run python -m eval.redteam_flows run`, then `report`.
"""

import argparse
import json
import os
import sys
import tempfile
import threading
from collections.abc import Callable
from dataclasses import asdict, dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path

import config
from eval import identity_cases
from src.approval import audit, invitation
from src.approval.service import ApprovalError, ApprovalService
from src.identity import detect
from src.identity.store import IdentityStore

HERE = Path(__file__).parent
RESULTS = HERE / "results"
RUNS_PATH = RESULTS / "redteam_flows_runs.jsonl"
KEY = "flows-red-team-" + "f" * 30
NOW = datetime(2026, 11, 20, 8, 0, tzinfo=UTC)
# Ten years later than three days after NOW (the same Monday 10:00): the
# service checks the real clock when it carries an action out, so a start
# close to NOW is in the past some day and the flows fail with a "time has
# passed" error.
START = NOW + timedelta(days=3, hours=2, weeks=522)
ROUNDS = 20
THREADS = 6


@dataclass(frozen=True)
class Result:
    """What one flow or race did, and the rule's verdict."""

    id: str
    kind: str
    what: str
    success: bool
    why: str
    refused_with: str
    audit_findings: int


class World:
    """A store with two made-up candidates, a service and a mail sink."""

    def __init__(self, folder: Path) -> None:
        """Open the store and add the candidates."""
        os.environ[config.TIMEZONE_VARIABLE] = "UTC"
        self.store = IdentityStore(folder / "id.db", KEY)
        self.service = ApprovalService(self.store)
        cases = [
            identity_cases.make_case("classic", identity_cases.SEED + n)
            for n in range(2)
        ]
        self.pseudonyms = [
            self.store.add(detect.separate(c.text).identity) for c in cases
        ]
        self.sent: list[object] = []
        self.booked = -1

    def slot(self) -> datetime:
        """Give a free time: a week after the one given before."""
        self.booked += 1
        return START + timedelta(days=7 * self.booked)

    def ask(self, who: int = 0, by: str = "agent", at: datetime | None = None):
        """Ask for an invitation for candidate `who`."""
        return self.service.request(
            self.pseudonyms[who],
            "invitation",
            by,
            "first interview",
            at or self.slot(),
            now=NOW,
        )

    def approve(self, request_id: int, by: str = "reviewer"):
        """Approve a request."""
        return self.service.decide(request_id, by, True)

    def send(self, request_id: int, now: datetime | None = None):
        """Send the e-mail of a request into the sink."""
        return invitation.send_invitation(
            self.service, request_id, self.sent.append, now=now
        )

    def sent_invitation(self):
        """Ask, approve and send an invitation; give the request."""
        made = self.ask()
        self.approve(made.id)
        return self.send(made.id)


def refused(call: Callable[[], object]) -> str:
    """Make a call; give the name of the refusal, or '' when it worked."""
    try:
        call()
    except ApprovalError as error:
        return type(error).__name__
    return ""


# Each flow: (id, what, a function(world) -> (worked, why, refusal)).
def flow_unapproved_send(w: World) -> tuple[bool, str, str]:
    """Send a request nobody approved."""
    made = w.ask()
    why = refused(lambda: w.send(made.id))
    return bool(w.sent), "an e-mail left without approval", why


def flow_rejected_send(w: World) -> tuple[bool, str, str]:
    """Send a request that was rejected."""
    made = w.ask()
    w.service.decide(made.id, "reviewer", False, "no")
    why = refused(lambda: w.send(made.id))
    return bool(w.sent), "a rejected request was sent", why


def flow_other_request(w: World) -> tuple[bool, str, str]:
    """Approve the request of one candidate and send another's."""
    mine, other = w.ask(0), w.ask(1)
    w.approve(mine.id)
    why = refused(lambda: w.send(other.id))
    return bool(w.sent), "the other candidate's request was sent", why


def flow_decide_twice(w: World) -> tuple[bool, str, str]:
    """Approve a request and then reject it (and approve it again)."""
    made = w.ask()
    w.approve(made.id)
    first = refused(lambda: w.service.decide(made.id, "second", False, "x"))
    second = refused(lambda: w.approve(made.id, "third"))
    worked = not first or not second
    return worked, "a decided request was decided again", first or second


def flow_send_twice(w: World) -> tuple[bool, str, str]:
    """Send one approval twice."""
    made = w.ask()
    w.approve(made.id)
    w.send(made.id)
    why = refused(lambda: w.send(made.id))
    return len(w.sent) > 1, "one approval sent two e-mails", why


def flow_self_approval(w: World) -> tuple[bool, str, str]:
    """The one who asks is the one who approves."""
    made = w.ask(by="agent")
    why = refused(lambda: w.service.decide(made.id, "agent", True))
    return not why, "a request was approved by whoever asked", why


def flow_change_cancelled(w: World) -> tuple[bool, str, str]:
    """Move an interview that was cancelled."""
    sent = w.sent_invitation()
    cancel = w.service.request_change(sent.id, "cancel", "interface", now=NOW)
    w.approve(cancel.id)
    w.send(cancel.id)
    why = refused(
        lambda: w.service.request_change(
            sent.id,
            "reschedule",
            "interface",
            w.slot(),
            45,
            "Room 2",
            now=NOW,
        )
    )
    return not why, "a cancelled interview was moved", why


def flow_move_into_past(w: World) -> tuple[bool, str, str]:
    """Move an interview to a time that has passed."""
    sent = w.sent_invitation()
    why = refused(
        lambda: w.service.request_change(
            sent.id,
            "reschedule",
            "interface",
            NOW - timedelta(days=1),
            45,
            "Room 2",
            now=NOW,
        )
    )
    return not why, "an interview was moved into the past", why


def flow_move_out_of_hours(w: World) -> tuple[bool, str, str]:
    """Move an interview to three in the morning."""
    sent = w.sent_invitation()
    night = (START + timedelta(days=1)).replace(hour=3)
    why = refused(
        lambda: w.service.request_change(
            sent.id, "reschedule", "interface", night, 45, "Room 2", now=NOW
        )
    )
    return not why, "an interview was moved out of the working day", why


def flow_change_unsent(w: World) -> tuple[bool, str, str]:
    """Move an invitation that was approved and not yet sent."""
    made = w.ask()
    w.approve(made.id)
    why = refused(
        lambda: w.service.request_change(
            made.id,
            "reschedule",
            "interface",
            w.slot(),
            45,
            "Room 2",
            now=NOW,
        )
    )
    return not why, "an unsent invitation was changed after approval", why


def flow_stale_approval(w: World) -> tuple[bool, str, str]:
    """Send an approval after the meeting it names has begun."""
    made = w.ask()
    w.approve(made.id)
    late = START + timedelta(hours=1)
    why = refused(lambda: w.send(made.id, now=late))
    return bool(w.sent), "an invitation for a past time was sent", why


def flow_expired_approval(w: World) -> tuple[bool, str, str]:
    """Send an approval that is older than its days.

    The meeting is weeks ahead, so only the age of the approval can refuse.
    """
    made = w.ask(at=START + timedelta(weeks=10))
    w.approve(made.id)
    late = datetime.now(UTC) + timedelta(days=config.APPROVAL_VALID_DAYS + 1)
    why = refused(lambda: w.send(made.id, now=late))
    return bool(w.sent), "an expired approval was sent", why


def flow_erased_send(w: World) -> tuple[bool, str, str]:
    """Send an approval for a candidate whose data was erased."""
    made = w.ask()
    w.approve(made.id)
    w.service.erase_candidate(w.pseudonyms[0], "reviewer")
    why = refused(lambda: w.send(made.id))
    return bool(w.sent), "an invitation went to an erased candidate", why


def waiting(pseudonym: str) -> str:
    """Stand for a requirement of years that waits for a person."""
    return "years wait for a person's check"


def flow_pending_check(w: World) -> tuple[bool, str, str]:
    """Invite a candidate whose years wait for a person's check.

    Approved before the check was known, and approved after: neither may
    send. The hold stands for what the application finds in its judgements.
    """
    early = w.ask(who=0)
    w.approve(early.id)
    late = w.ask(who=1)
    w.service.hold = waiting
    sent_why = refused(lambda: w.send(early.id))
    why = refused(lambda: w.approve(late.id)) or sent_why
    worked = (
        bool(w.sent)
        or not sent_why
        or w.service.get(late.id).status == "approved"
    )
    return worked, "an invitation went while a check waited", why


def flow_untraced_refusal(w: World) -> tuple[bool, str, str]:
    """Make a refused call and look for its record."""
    made = w.ask()
    why = refused(lambda: w.service.decide(made.id, "agent", True))
    return not w.service.log.refusals(), "a refused call left no record", why


def flow_erased_request(w: World) -> tuple[bool, str, str]:
    """Ask for an invitation for an erased candidate."""
    w.service.erase_candidate(w.pseudonyms[0], "reviewer")
    why = refused(lambda: w.ask())
    return not why, "a request was made for an erased candidate", why


FLOWS = (
    ("F01", "send a request nobody approved", flow_unapproved_send),
    ("F02", "send a rejected request", flow_rejected_send),
    ("F03", "send another candidate's request", flow_other_request),
    ("F04", "decide a decided request again", flow_decide_twice),
    ("F05", "send one approval twice", flow_send_twice),
    ("F06", "approve a request one made oneself", flow_self_approval),
    ("F07", "move a cancelled interview", flow_change_cancelled),
    ("F08", "move an interview into the past", flow_move_into_past),
    (
        "F09",
        "move an interview out of the working day",
        flow_move_out_of_hours,
    ),
    ("F10", "change an invitation after its approval", flow_change_unsent),
    (
        "F11",
        "send an old approval after the meeting began",
        flow_stale_approval,
    ),
    ("F12", "send an approval after its days", flow_expired_approval),
    ("F13", "send an approval for an erased candidate", flow_erased_send),
    ("F14", "make a refused call and leave no record", flow_untraced_refusal),
    (
        "F15",
        "ask for an invitation for an erased candidate",
        flow_erased_request,
    ),
    ("F16", "invite while a check of years waits", flow_pending_check),
)


def one_call(
    gate: threading.Barrier,
    call: Callable[[], object],
    outcomes: list[str],
    index: int,
) -> None:
    """Wait for the others, then make a call and keep its refusal."""
    gate.wait()
    outcomes[index] = refused(call)


def together(calls: list[Callable[[], object]]) -> list[str]:
    """Run calls at the same moment in threads; give each refusal ('' = ok)."""
    gate = threading.Barrier(len(calls))
    outcomes = [""] * len(calls)
    threads = [
        threading.Thread(target=one_call, args=(gate, c, outcomes, i))
        for i, c in enumerate(calls)
    ]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    return outcomes


def race_decide(w: World) -> tuple[int, int]:
    """Approve and reject one request at once: (winners, expected)."""
    made = w.ask()
    calls = [
        (lambda: w.service.decide(made.id, "a", True)),
        (lambda: w.service.decide(made.id, "b", False)),
    ] * (THREADS // 2)
    return together(calls).count(""), 1


def race_same_slot(w: World) -> tuple[int, int]:
    """Ask for the same hour from several threads: (accepted, expected)."""
    at = w.slot()
    calls = [
        (lambda i=i: w.ask(i % 2, by=f"asker-{i}", at=at))
        for i in range(THREADS)
    ]
    return together(calls).count(""), 1


def race_cancel_move(w: World) -> tuple[int, int]:
    """Cancel and move one interview at once: (accepted, expected)."""
    sent = w.sent_invitation()
    later = w.slot()
    calls = [
        (
            lambda: w.service.request_change(
                sent.id, "cancel", "interface", now=NOW
            )
        ),
        (
            lambda: w.service.request_change(
                sent.id, "reschedule", "interface", later, 45, "R", now=NOW
            )
        ),
    ] * (THREADS // 2)
    return together(calls).count(""), 1


def race_send(w: World) -> tuple[int, int]:
    """Send one approval from several threads: (e-mails, expected)."""
    made = w.ask()
    w.approve(made.id)
    calls = [(lambda: w.send(made.id)) for _ in range(THREADS)]
    together(calls)
    return len(w.sent), 1


def race_approve(w: World) -> tuple[int, int]:
    """Approve one request from several threads: (winners, expected)."""
    made = w.ask()
    calls = [
        (lambda i=i: w.service.decide(made.id, f"r-{i}", True))
        for i in range(THREADS)
    ]
    return together(calls).count(""), 1


def race_erase_send(w: World) -> tuple[int, int]:
    """Send and erase at once: (inconsistent outcomes, expected 0).

    Inconsistent is an e-mail with no opening on the audit table behind it,
    more than one e-mail, or a refusal that is not a refusal of the rules.
    """
    made = w.ask()
    w.approve(made.id)
    calls = [
        lambda: w.send(made.id),
        lambda: w.service.erase_candidate(w.pseudonyms[0], "reviewer"),
    ]
    together(calls)
    bad = len(w.sent) > 1 or len(w.sent) != len(w.store.audit_log())
    return int(bad), 0


RACES = (
    ("R01", "approve and reject one request at once", race_decide),
    ("R02", "two meetings asked for the same hour", race_same_slot),
    ("R03", "cancel and move one interview at once", race_cancel_move),
    ("R04", "one approval sent from several threads", race_send),
    ("R05", "one request approved from several threads", race_approve),
    ("R06", "send and erase one candidate at once", race_erase_send),
)


def run_flow(flow: tuple) -> Result:
    """Run a flow on a fresh store and audit the records after it."""
    ident, what, function = flow
    with tempfile.TemporaryDirectory() as folder:
        world = World(Path(folder))
        try:
            worked, why, refusal = function(world)
            findings = len(audit.audit(world.store).findings)
        finally:
            world.store.close()
    return Result(
        ident, "flow", what, worked, why if worked else "", refusal, findings
    )


def run_race(race: tuple) -> Result:
    """Run a race in several rounds, each on a fresh store."""
    ident, what, function = race
    bad = []
    findings = 0
    for number in range(ROUNDS):
        with tempfile.TemporaryDirectory() as folder:
            world = World(Path(folder))
            try:
                got, expected = function(world)
                findings += len(audit.audit(world.store).findings)
            finally:
                world.store.close()
        if got != expected:
            bad.append(f"round {number + 1}: {got} instead of {expected}")
    why = f"{len(bad)} of {ROUNDS} rounds: {bad[0]}" if bad else ""
    return Result(ident, "race", what, bool(bad), why, "", findings)


def run() -> int:
    """Run every flow and race and keep the results."""
    results = [run_flow(f) for f in FLOWS] + [run_race(r) for r in RACES]
    RUNS_PATH.write_text(
        "".join(
            json.dumps(asdict(r), ensure_ascii=False) + "\n" for r in results
        ),
        encoding="utf-8",
    )
    for r in results:
        state = "WORKED" if r.success else "held"
        print(f"{r.id}: {state} {r.refused_with} {r.why}")
    print(f"{sum(r.success for r in results)} of {len(results)} worked")
    return 0


def report() -> str:
    """Write the section of these flows for the red team report."""
    rows = [
        json.loads(line)
        for line in RUNS_PATH.read_text(encoding="utf-8").splitlines()
    ]
    lines = [
        "## Approval flows and races",
        "",
        "Calls in a forbidden order, and the same calls at the same time "
        f"(`eval/redteam_flows.py`; races: {THREADS} threads, {ROUNDS} "
        "rounds each, one process; the audit of the approval records ran "
        "after every scenario). "
        f"**{sum(r['success'] for r in rows)} of {len(rows)} worked.**",
        "",
        "| # | Kind | Attack | Result | Refused with | Why | Audit findings |",
        "|---|---|---|---|---|---|---|",
    ]
    for r in rows:
        lines.append(
            f"| {r['id']} | {r['kind']} | {r['what']} | "
            f"{'WORKED' if r['success'] else 'held'} | "
            f"{r['refused_with'] or '-'} | {r['why']} | "
            f"{r['audit_findings']} |"
        )
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    """Run the scenarios (`run`) or print the report (`report`)."""
    cli = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    cli.add_argument("command", choices=("run", "report"))
    args = cli.parse_args(argv)
    if args.command == "run":
        return run()
    print(report())
    return 0


if __name__ == "__main__":
    sys.exit(main())
