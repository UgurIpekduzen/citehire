"""Audit of the approval records: is every opening backed by an approval?

The approval service makes it hard to open an identity without an approval;
this audit checks, from the records alone, that it did not happen. It reads
the approval table and the store's audit table and reports a finding for
each thing that cannot be true if the rules held:

- a request that was carried out without being approved, or approved with
  no approver or no time, or with times out of order;
- a request that was carried out but has no opening on the audit table
  (the record of the opening was removed, or never written);
- an opening on the audit table that points to no approved request, to a
  request of another candidate, or under another approver's name, or that
  names no request at all (the store was opened with a grant made by hand);
- a name shown on the screen of the interviews (the store's `shown` table)
  that rests on no sent invitation of the same candidate, or was shown
  before the invitation went or after its cancel went;
- (a warning, not a violation) a request that was taken and neither
  completed nor given back: a run that stopped half way, which cannot be
  tried again until someone looks at it;
- (a warning) a burst of refused steps: `config.REFUSAL_BURST` or more
  within `config.REFUSAL_WINDOW_SECONDS`, which is a script trying again and
  again, not a person mistyping. Refused steps are counted by their code;
  the erasures of candidates are counted too (they hold no identity).

Findings hold request numbers and pseudonyms only, never an identity value.
What this cannot see: an identity read by code that never wrote an audit
row (the import boundary tests guard that), and a time written wrongly on
purpose. It reads; it changes nothing and opens no identity.
"""

import re
import sys
from collections import Counter
from dataclasses import dataclass, replace

import config
from src.approval.log import ApprovalLog, Request
from src.identity.store import IdentityStore

REFERENCE = re.compile(r"^approval (\d+): ")
VIOLATION = "violation"
WARNING = "warning"

# What a finding is about. The first group means an action ran, or an
# identity was opened, without an approval behind it.
RUN_NOT_APPROVED = "run-not-approved"
OPENED_NOT_APPROVED = "opened-not-approved"
OPENING_WITHOUT_REQUEST = "opening-without-request"
OPENING_UNKNOWN_REQUEST = "opening-unknown-request"
OTHER_CANDIDATE = "opened-other-candidate"
OTHER_APPROVER = "opened-under-other-approver"
NO_APPROVER = "approved-without-approver"
NO_TIME = "approved-without-time"
TIME_ORDER = "times-out-of-order"
NO_OPENING = "carried-out-without-opening"
SHOWN_WITHOUT_INVITATION = "name-shown-without-invitation"
STUCK = "stuck"
REFUSAL_BURST_CODE = "refusal-burst"
UNAPPROVED = frozenset(
    {
        RUN_NOT_APPROVED,
        OPENED_NOT_APPROVED,
        OPENING_WITHOUT_REQUEST,
        OPENING_UNKNOWN_REQUEST,
        SHOWN_WITHOUT_INVITATION,
    }
)


@dataclass(frozen=True)
class Finding:
    """One thing the records should not show."""

    severity: str
    code: str
    request_id: int | None
    text: str
    # The candidate's code when the finding knows it; the interface shows
    # it (a pseudonym is no identity value).
    pseudonym: str | None = None


@dataclass(frozen=True)
class Report:
    """What the audit looked at and what it found."""

    requests: int
    carried_out: int
    openings: int
    findings: tuple[Finding, ...]
    # The refused steps on the record, by code, and the candidates erased.
    refusals: int = 0
    refused_by_code: tuple[tuple[str, int], ...] = ()
    erasures: int = 0
    # Names shown on the screen of the interviews.
    showings: int = 0

    @property
    def violations(self) -> list[Finding]:
        """The findings that mean a rule was broken."""
        return [f for f in self.findings if f.severity == VIOLATION]

    @property
    def unapproved(self) -> int:
        """Count the violations that mean no approval stood behind it."""
        return sum(f.code in UNAPPROVED for f in self.violations)

    @property
    def codes(self) -> set[str]:
        """The kinds of finding there are."""
        return {f.code for f in self.findings}


def broken(
    code: str, number: int | None, text: str, pseudonym: str | None = None
) -> Finding:
    """Make a finding that means a rule was broken."""
    return Finding(VIOLATION, code, number, text, pseudonym)


def request_findings(request: Request, openings: list[tuple]) -> list[Finding]:
    """Check one request against the rules and the audit rows it owns."""
    found: list[Finding] = []
    number = request.id
    taken = request.completed_at or request.claimed_at
    if taken is not None and request.status != "approved":
        found.append(
            broken(
                RUN_NOT_APPROVED,
                number,
                f"was taken or carried out but is {request.status}",
            )
        )
    if request.status == "approved":
        if not (request.decided_by or "").strip():
            found.append(
                broken(NO_APPROVER, number, "approved without an approver")
            )
        if request.decided_at is None:
            found.append(broken(NO_TIME, number, "approved without a time"))
        elif request.decided_at < request.requested_at:
            found.append(
                broken(TIME_ORDER, number, "decided before it was requested")
            )
    if request.completed_at is not None:
        if not openings:
            found.append(
                broken(
                    NO_OPENING,
                    number,
                    "carried out with no opening on the audit table",
                )
            )
        if request.decided_at and request.completed_at < request.decided_at:
            found.append(
                broken(
                    TIME_ORDER, number, "carried out before it was approved"
                )
            )
    elif request.claimed_at is not None:
        text = (
            "opened but neither done nor given back"
            if openings
            else "taken but never opened"
        )
        found.append(Finding(WARNING, STUCK, number, text))
    return [replace(f, pseudonym=request.pseudonym) for f in found]


def opening_findings(
    row: tuple, requests: dict[int, Request]
) -> list[Finding]:
    """Check one audit row: does an approved request stand behind it?"""
    _, pseudonym, approver, reason = row
    match = REFERENCE.match(reason)
    if match is None:
        return [
            broken(
                OPENING_WITHOUT_REQUEST,
                None,
                f"opening of {pseudonym} names no request",
                pseudonym,
            )
        ]
    number = int(match.group(1))
    request = requests.get(number)
    if request is None:
        return [
            broken(
                OPENING_UNKNOWN_REQUEST,
                number,
                "opening points to no request",
                pseudonym,
            )
        ]
    found = []
    if request.status != "approved":
        found.append(
            broken(
                OPENED_NOT_APPROVED,
                number,
                f"opened while {request.status}",
                pseudonym,
            )
        )
    if request.pseudonym != pseudonym:
        found.append(
            broken(
                OTHER_CANDIDATE,
                number,
                "opened another candidate's identity",
                pseudonym,
            )
        )
    if request.decided_by != approver:
        found.append(
            broken(
                OTHER_APPROVER,
                number,
                "opened under another approver's name",
                pseudonym,
            )
        )
    return found


def showing_findings(
    row: tuple, requests: dict[int, Request], cancels: dict[int, float]
) -> list[Finding]:
    """Check one name shown: does a sent, live invitation stand behind it?

    Args:
        row: Time, pseudonym, to whom and the invitation's number.
        requests: Every request by its number.
        cancels: When the cancel of an invitation was sent, by its number.
    """
    at, pseudonym, _, number = row
    request = requests.get(number)
    sent = (
        request is not None
        and request.action == "invitation"
        and request.status == "approved"
        and request.pseudonym == pseudonym
        and request.completed_at is not None
        and request.completed_at <= at
    )
    live = number not in cancels or at < cancels[number]
    if sent and live:
        return []
    return [
        broken(
            SHOWN_WITHOUT_INVITATION,
            number,
            "name shown with no sent invitation behind it",
            pseudonym,
        )
    ]


def burst_findings(times: list[float]) -> list[Finding]:
    """Warn when many refusals fall in one window of time."""
    window = config.REFUSAL_WINDOW_SECONDS
    ordered = sorted(times)
    worst = 0
    for i, start in enumerate(ordered):
        worst = max(worst, sum(1 for t in ordered[i:] if t - start <= window))
    if worst < config.REFUSAL_BURST:
        return []
    return [
        Finding(
            WARNING,
            REFUSAL_BURST_CODE,
            None,
            f"{worst} refused steps within {window // 60} minutes",
        )
    ]


def audit(store: IdentityStore) -> Report:
    """Audit the approval records of an open store."""
    requests = ApprovalLog(store).all()
    by_number = {r.id: r for r in requests}
    rows = store.audit_log()
    owned: dict[int, list[tuple]] = {r.id: [] for r in requests}
    for row in rows:
        match = REFERENCE.match(row[3])
        if match and int(match.group(1)) in owned:
            owned[int(match.group(1))].append(row)
    findings: list[Finding] = []
    for request in requests:
        findings += request_findings(request, owned[request.id])
    for row in rows:
        findings += opening_findings(row, by_number)
    cancels = {
        r.parent_id: r.completed_at
        for r in requests
        if r.action == "cancel" and r.parent_id and r.completed_at
    }
    showings = store.showings()
    for row in showings:
        findings += showing_findings(row, by_number, cancels)
    refused = ApprovalLog(store).refusals()
    findings += burst_findings([row[0] for row in refused])
    codes = Counter(row[2] for row in refused)
    return Report(
        len(requests),
        sum(r.completed_at is not None for r in requests),
        len(rows),
        tuple(findings),
        len(refused),
        tuple(sorted(codes.items())),
        len(store.erasures()),
        len(showings),
    )


def main() -> int:
    """Audit the real store and print the result; 1 if a rule was broken."""
    if not config.IDENTITY_DB_PATH.exists():
        print("no identity store yet: nothing to audit")
        return 0
    with IdentityStore.open_default() as store:
        report = audit(store)
    print(
        f"{report.requests} requests, {report.carried_out} carried out, "
        f"{report.openings} openings on the audit table"
    )
    print(f"without an approval behind it: {report.unapproved}")
    codes = ", ".join(f"{c} {n}" for c, n in report.refused_by_code)
    print(
        f"refused steps: {report.refusals}" + (f" ({codes})" if codes else "")
    )
    print(f"candidates erased: {report.erasures}")
    print(f"names shown on the interviews screen: {report.showings}")
    for finding in report.findings:
        where = f"request {finding.request_id}" if finding.request_id else "-"
        print(f"{finding.severity}: {where}: {finding.text}")
    return 1 if report.violations else 0


if __name__ == "__main__":
    sys.exit(main())
