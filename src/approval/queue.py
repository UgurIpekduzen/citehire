"""The approval list a person pages through: filters, order and pages.

Pure functions over the requests of the approval log. The interface asks
for one page at a time (`GET /approvals/page`) instead of every request:
the records are never deleted, so the whole list grows without end. The
counts of the filters come from here too, so the interface no longer
counts the list itself.

What this module does not do: it decides, sends and hides nothing in the
store. The record audit (`task approvals-audit`), the audit panel and the
interview strip still read every request through `ApprovalLog.all`.
"""

from dataclasses import dataclass
from datetime import datetime

from src.approval.log import Request
from src.approval.service import replaced_by

# The groups of the list in the order a person meets them: what is still
# to be done first. "edited" holds the invitations closed because a person
# edited them (a new request took their place); they were counted as
# rejected until 2026-12-10, though nobody turned them down.
STATES = ("pending", "approved", "sent", "rejected", "edited")
FILTERS = (*STATES, "all")

# How long the requests of a cancelled interview stay in the list after the
# cancellation was sent (decided 2026-12-03, by the interface until it
# moved here). They are only left out of the list and its counts: the
# records stay, the audit reads them, and a link to one still opens it.
KEEP_CANCELLED_DAYS = 30

# A page of the list: 30 decided 2026-12-04 on the sketch (about two
# screens of the list); a page may hold a few more to keep a chain whole.
PAGE_SIZE = 30
# The most one call may ask for: the interface reloads what it has shown
# after a decision in one call.
MAX_PAGE = 300


def state_of(request: Request) -> str:
    """Return the group of a request: sent once carried out, else status.

    A request closed by an edit is "edited", not "rejected".
    """
    if request.completed_at is not None:
        return "sent"
    if request.status == "rejected" and replaced_by(request) is not None:
        return "edited"
    return request.status


def root_of(request: Request) -> int:
    """Return the number of the interview a request belongs to."""
    return request.parent_id if request.parent_id is not None else request.id


def cancel_times(requests: list[Request]) -> dict[int, float]:
    """Return when each cancelled interview was cancelled, by its number.

    Only a cancellation that was sent counts; one that waits does not.
    One pass over the list, so a long log costs no more than its length.
    """
    return {
        r.parent_id: r.completed_at
        for r in requests
        if r.action == "cancel"
        and r.parent_id is not None
        and r.completed_at is not None
    }


def old_cancels_of(requests: list[Request], now: float) -> set[int]:
    """Return the numbers of the requests of long-cancelled interviews.

    Those of an interview whose cancellation went out more than
    KEEP_CANCELLED_DAYS days before `now` (epoch seconds).
    """
    limit = now - KEEP_CANCELLED_DAYS * 86_400
    times = cancel_times(requests)
    return {
        r.id
        for r in requests
        if (at := times.get(root_of(r))) is not None and at < limit
    }


def counts(requests: list[Request]) -> dict[str, int]:
    """Return how many requests each group holds."""
    found = dict.fromkeys(STATES, 0)
    for request in requests:
        found[state_of(request)] += 1
    return found


def first_filter(found: dict[str, int]) -> str:
    """Return the filter the list opens on.

    What waits for a decision, else what waits to be sent again, else
    everything.
    """
    if found["pending"] > 0:
        return "pending"
    if found["approved"] > 0:
        return "approved"
    return "all"


def _starts(request: Request) -> float:
    """The start of the meeting as epoch seconds; a bad value sorts last."""
    try:
        return datetime.fromisoformat(request.starts_at).timestamp()
    except ValueError:
        return float("inf")


def ordered(requests: list[Request], state: str) -> list[Request]:
    """Return the requests of a group in the list's order.

    What still waits is ordered by its meeting, the nearest first; what is
    done, by its request, the newest first.
    """
    if state in ("pending", "approved"):
        return sorted(requests, key=lambda r: (_starts(r), r.id))
    return sorted(requests, key=lambda r: -r.id)


def matches(request: Request, candidate: str) -> bool:
    """Whether a typed code is anywhere in the candidate code, any case."""
    wanted = candidate.strip().upper()
    return wanted == "" or wanted in request.pseudonym.upper()


def sequence(requests: list[Request], state: str, candidate: str) -> list:
    """Return the whole list for a filter and a typed code, group by group.

    Each entry is a (group, request) pair; the interface draws a heading
    where the group changes.
    """
    out = []
    for group in STATES:
        if state not in ("all", group):
            continue
        members = [
            r
            for r in requests
            if state_of(r) == group and matches(r, candidate)
        ]
        out.extend((group, r) for r in ordered(members, group))
    return out


def page_end(entries: list, offset: int, limit: int) -> int:
    """Return where a page that starts at `offset` ends.

    The page holds `limit` entries and goes on while the next one belongs
    to the same interview as the last, so a chain that stands together in
    the list is never cut between two pages.
    """
    end = min(offset + limit, len(entries))
    while (
        0 < end < len(entries)
        and end > offset
        and root_of(entries[end][1]) == root_of(entries[end - 1][1])
    ):
        end += 1
    return end


def chains(requests: list[Request], shown: list[Request]) -> list[Request]:
    """Return every request of the interviews a page shows, oldest first.

    The interface needs them for the steps of a request and for the
    "cancelled later" mark, also when they stand on another page.
    """
    roots = {root_of(r) for r in shown}
    return [r for r in requests if root_of(r) in roots]


@dataclass(frozen=True)
class Page:
    """One page of the approval list and what the filters count."""

    # The filter the page was made for (the opening one when none asked).
    state: str
    # (group, request) pairs in the list's order.
    entries: list
    # Every request of the interviews on the page and of the one linked.
    related: list[Request]
    # The request asked for by number when the page does not hold it.
    linked: Request | None
    counts: dict[str, int]
    # How many of each group the filter and the typed code give.
    groups: dict[str, int]
    # How many entries the filter and the typed code give in all.
    total: int
    # Requests of long-cancelled interviews, listed or not: the interface
    # offers to show or hide them.
    hidden: int
    next_offset: int | None


def page(
    requests: list[Request],
    now: float,
    *,
    state: str | None = None,
    candidate: str = "",
    old_cancels: bool = False,
    offset: int = 0,
    limit: int = PAGE_SIZE,
    request_id: int | None = None,
) -> Page:
    """Return one page of the list.

    Args:
        requests: every request of the log.
        now: the moment (epoch seconds) the old cancellations are counted
            from.
        state: a group or "all"; None opens on `first_filter`.
        candidate: a typed part of a candidate code.
        old_cancels: list the old cancellations too.
        offset: where the page starts in the filtered list.
        limit: how many entries a page holds before a chain is completed.
        request_id: a request to return even when the page lacks it (a
            link); it is returned whatever the filters say.
    """
    old = old_cancels_of(requests, now)
    shown = (
        list(requests)
        if old_cancels
        else [r for r in requests if r.id not in old]
    )
    found = counts(shown)
    chosen = state if state is not None else first_filter(found)
    entries = sequence(shown, chosen, candidate)
    end = page_end(entries, offset, limit)
    part = entries[offset:end]
    on_page = [r for _, r in part]
    linked = None
    if request_id is not None and all(r.id != request_id for r in on_page):
        linked = next((r for r in requests if r.id == request_id), None)
    with_link = on_page + ([linked] if linked is not None else [])
    return Page(
        state=chosen,
        entries=part,
        related=chains(requests, with_link),
        linked=linked,
        counts=found,
        groups=counts([r for _, r in entries]),
        total=len(entries),
        hidden=len(old),
        next_offset=end if end < len(entries) else None,
    )
