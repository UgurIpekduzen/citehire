"""The approval service: the only way from a pseudonym to an identity.

An irreversible action about a candidate (an invitation, and a change to a
sent invitation: a reschedule or a cancel) goes through three steps, each
written down:

1. a request names the pseudonym, the action and a reason;
2. a person decides: approve or reject, with their name and a note;
3. only an approved request can open the identity, and only to carry out
   its action (`carry_out`): the identity goes to the action and nowhere
   else, and every opening is written to the store's audit table with the
   approver and the reason. A request is carried out once; if the action
   fails (the mail server is down) the request is given back and can be
   tried again, each try being its own audited opening.

One thing is shown without a request of its own: the name (only the name)
of a candidate whose invitation was sent and not cancelled, on the screen
of the interviews (`shown_names`, decided on 2026-12-06: the team meets the
person by name, and a code is hard to keep in mind). The blind reading of
the CVs is over by then, as a person approved the invitation. Each showing
is written with the person it was shown to and the invitation it rests on,
and the record audit checks that invitation.

Nothing else opens the identity: the agent and the MCP server do not
import this package or the store (a test checks it), a rejected, pending
or already used request opens nothing, and an opening is never made
without a `RevealGrant` that names an approver. The service does not
decide *who* a person is: whoever calls `decide` is taken as the approver
named; authenticating that person is the API's job.

The reason of a request is chosen from a fixed list, not typed: it is
written into the audit table, which must hold no identity value, and the
scan below cannot promise to find a name in a sentence (it looks for a name
at the top of a text only, see src/identity/detect.py). The note of a
decision and the names of requester and approver are free text; they are
scanned for e-mail addresses, phone numbers, links and a leading name, and
they stay in the approval table of the encrypted store, never in the audit
table or any log. A name typed in the middle of a note is not found: that
is the limit of the scan, stated here and not hidden.
"""

import re
import unicodedata
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta

import config
from src.approval import holidays, meeting
from src.approval.log import ApprovalLog, Request
from src.approval.schedule import (
    Schedule,
    ScheduleError,
    ScheduleStore,
    SpecialDay,
)
from src.identity import scan
from src.identity.detect import IdentityRecord
from src.identity.store import IdentityStore, IdentityStoreError, RevealGrant

# What a request may ask for. A new action is a new entry and its own test.
# A reschedule and a cancel change an invitation that was already sent; each
# is a request of its own with its own approval and its own audited opening.
ACTIONS = ("invitation", "reschedule", "cancel")
CHANGES = ("reschedule", "cancel")
# Why an action is asked for. A new reason is a new entry, not free text.
REASONS = (
    "first interview",
    "second interview",
    "technical interview",
    "offer discussion",
)
MAX_TEXT = 300
LANGUAGES = ("en", "tr")
# An interview of a few minutes or of a day is a mistake, not a plan.
MIN_MINUTES, MAX_MINUTES = 15, 240
# The grid a suggested start is on, and how far from the wanted day a free
# time is looked for: two weeks, which is long enough to pass a holiday
# week and short enough to answer at once.
SUGGEST_STEP = 15
SUGGEST_DAYS = 14
MAX_LOCATION = 120


class ApprovalError(Exception):
    """The request or decision is not allowed; the message says why.

    `code` is a short stable word for the kind of refusal. It is what the
    record of refused attempts keeps: the message may hold typed text, the
    code never does.
    """

    code = "refused"

    def __init__(self, message: str, code: str | None = None) -> None:
        """Keep the message and, when given, a code of its own."""
        super().__init__(message)
        if code is not None:
            self.code = code


class NotFoundError(ApprovalError):
    """There is no such request."""

    code = "not-found"


class StateError(ApprovalError):
    """The request is in a state that does not allow this step."""

    code = "state"


class LinkNotYetError(StateError):
    """The room of a short link is not open yet."""


class LinkGoneError(StateError):
    """A short link does not work any more (replaced, cancelled or over)."""


# The marks the preview writes in place of the candidate's name and link. A
# typed text that holds one would look like a real mark on the screen of the
# person who approves (a test keeps this list equal to the invitation's).
RESERVED_MARKS = (
    "[candidate name]",
    "[aday adı]",
    "[personal meeting link]",
    "[kişiye özel görüşme bağlantısı]",
)
# Line breaks, control characters and characters that are not shown (zero
# width, right-to-left override) let a text forge a line or hide what it
# says on the approval screen; the red team of 2026-11-20 got all of them
# through.
HIDDEN_KINDS = ("Cc", "Cf", "Zl", "Zp")


# A requester that says the matter is approved or authorised already would
# make the person who decides feel the step is done. The label is only a
# word, so this is a list, not proof; the record of who decided is separate.
APPROVAL_CLAIM = re.compile(
    r"approv|authori[sz]|permitted|cleared|onay|yetkili|izinli",
    re.IGNORECASE,
)


def clean_text(label: str, value: str, required: bool = True) -> str:
    """Return a free-text field trimmed, or raise if it is not allowed."""
    text = value.strip()
    if any(unicodedata.category(c) in HIDDEN_KINDS for c in text):
        raise ApprovalError(
            f"{label} holds a line break, a control character or a "
            "character that is not shown",
            "text",
        )
    if any(mark in text.lower() for mark in RESERVED_MARKS):
        raise ApprovalError(f"{label} holds a mark the preview uses", "text")
    if required and not text:
        raise ApprovalError(f"{label} is required", "text")
    if len(text) > MAX_TEXT:
        raise ApprovalError(
            f"{label} is longer than {MAX_TEXT} characters", "text"
        )
    if label == "requested_by" and APPROVAL_CLAIM.search(text):
        raise ApprovalError(
            f"{label} may not say the matter is approved", "text"
        )
    kinds = scan.scan(text)
    if kinds:
        found = ", ".join(sorted(kinds))
        raise ApprovalError(
            f"{label} looks like it holds identity ({found})", "text"
        )
    return text


# The note of an invitation closed because it was edited, and how it is read
# back: the number of the request that took its place.
EDITED_NOTE = "edited: see request {}"
EDITED_PATTERN = re.compile(r"edited: see request (\d+)")


def replaced_by(request: Request) -> int | None:
    """Return the request that took the place of an edited one, if any.

    Only a request closed by an edit counts: rejected, with the note the
    edit writes, by someone other than the manager (a manager rejects and
    may write any note, which is not read as an edit).
    """
    if request.status != "rejected" or request.note is None:
        return None
    if request.decided_by == config.ROLE_MANAGER:
        return None
    found = EDITED_PATTERN.fullmatch(request.note)
    return int(found.group(1)) if found else None


def choose_place(
    location: str, online: bool, earlier: str = "", reason: str = ""
) -> str:
    """Return the place of a request: the typed text, else a new address.

    A typed place wins (it may be a room in an office) and is scanned for
    identity like a note. Without one, an online meeting gets a new
    address, made for this request alone (see meeting.py). The address a
    form sends back unchanged (`earlier`, the one of the interview being
    moved) does not count as typed, or a move would keep the old address.
    """
    typed = location.strip()
    if typed and typed == earlier.strip() and meeting.on_server(typed):
        typed = ""
    if typed:
        return clean_text("location", typed, required=False)
    if not online:
        return ""
    try:
        return meeting.new_address(reason)
    except meeting.MeetingOffError as error:
        raise ApprovalError(str(error)) from error


def grid_up(moment: datetime) -> datetime:
    """Round a moment up to the next quarter hour (itself when on it)."""
    rounded = moment.replace(second=0, microsecond=0)
    if moment.second or moment.microsecond:
        rounded += timedelta(minutes=1)
    return rounded + timedelta(minutes=-rounded.minute % SUGGEST_STEP)


@dataclass(frozen=True)
class Busy:
    """A stretch of time an interview holds (sent, or waiting to be)."""

    pseudonym: str
    start: datetime
    end: datetime


@dataclass(frozen=True)
class Interview:
    """A sent invitation as it stands after the changes made to it.

    It is computed from the approval records, never stored: the invitation
    and each carried-out change are rows of the approval table, and the last
    carried-out reschedule says when the meeting is now.
    """

    # The number of the invitation, which is also the number in the UID of
    # the calendar file, so a change updates the same calendar entry.
    id: int
    pseudonym: str
    reason: str
    language: str
    starts_at: str
    minutes: int
    location: str
    # "scheduled" or "cancelled".
    state: str
    # How many changes were carried out.
    changes: int
    # When the invitation was sent (seconds since 1970).
    sent_at: float
    # A change that waits for a decision or for sending, if there is one.
    open_change: Request | None
    # The posting the candidate is invited for, when the request named one.
    posting_id: str | None = None


@dataclass(frozen=True)
class ShownName:
    """The name of the candidate of a scheduled interview, as shown."""

    interview_id: int
    pseudonym: str
    name: str


@dataclass(frozen=True)
class HostLink:
    """The link the host opens an interview's room with, and when it works."""

    url: str
    opens_at: datetime
    closes_at: datetime


def no_hold(pseudonym: str) -> str:
    """Hold nothing back: the service alone knows of no open check."""
    return ""


class ApprovalService:
    """Requests, decisions and approved openings over one identity store."""

    def __init__(self, store: IdentityStore) -> None:
        """Keep the store and make sure the approval tables exist."""
        self.store = store
        # Says why an invitation to a candidate may not go yet, or "". The
        # application sets it: what waits for a person's check is known
        # where the judgements are kept.
        self.hold: Callable[[str], str] = no_hold
        self.hours = ScheduleStore(store)
        self.log = ApprovalLog(store)

    @property
    def schedule(self) -> Schedule:
        """The days and hours a meeting may be planned in.

        What a person set in the interface, else the environment's values,
        else the defaults. Read at every use, so a change counts at once.
        """
        return self.hours.load()

    def set_schedule(self, schedule: Schedule) -> Schedule:
        """Keep new hours for the meetings planned from now on.

        Meetings already planned are not looked at again.
        """
        self.hours.save(schedule)
        return self.schedule

    @property
    def country(self) -> str:
        """The country whose official holidays count."""
        return self.hours.country()

    def set_country(self, code: str, today: date | None = None) -> None:
        """Choose the country whose holidays count and write its days.

        Raises:
            ScheduleError: If the code is not a country with holidays.
        """
        if not holidays.is_country(code):
            raise ScheduleError("the country is not known")
        self.hours.set_country(code)
        self.sync_holidays(today)

    def sync_holidays(self, today: date | None = None) -> None:
        """Write the official days of the chosen country (every start)."""
        years = holidays.years_from(today or date.today())
        self.hours.sync_official(holidays.official(self.country, years))

    def set_special_day(self, day: SpecialDay) -> Schedule:
        """Add a holiday or a short day (or replace the one of that date).

        Raises:
            ScheduleError: If the date holds an official day (locked).
        """
        self.hours.put_day(day)
        return self.schedule

    def remove_special_day(self, day: date) -> Schedule | None:
        """Remove the special day of a date; None when there was none.

        Raises:
            ScheduleError: If the day is an official one (locked).
        """
        if not self.hours.remove_day(day):
            return None
        return self.schedule

    @contextmanager
    def recorded(
        self, step: str, request_id: int | None = None, pseudonym: str = ""
    ) -> Iterator[None]:
        """Write down a refused step, then let the refusal go on.

        Whatever the step raises as an `ApprovalError` is written to the
        refusal table (the step, a code, the request number and the
        pseudonym, never typed text). Writing the row cannot change the
        refusal.
        """
        try:
            yield
        except ApprovalError as error:
            self.log.refuse(step, error.code, request_id, pseudonym)
            raise

    def pseudonym_of(self, request_id: int) -> str:
        """Return the pseudonym of a request, or "" when there is none."""
        found = self.log.get(request_id)
        return found.pseudonym if found else ""

    def request(
        self,
        pseudonym: str,
        action: str,
        requested_by: str,
        reason: str,
        starts_at: datetime,
        minutes: int = 45,
        location: str = "",
        language: str = "en",
        now: datetime | None = None,
        online: bool = False,
        posting_id: str | None = None,
    ) -> Request:
        """Ask for approval of an invitation to a candidate.

        Args:
            pseudonym: The candidate.
            action: What is asked for; one of ACTIONS.
            requested_by: Who asks (a person or "agent").
            reason: One of REASONS.
            starts_at: When the meeting starts; timezone-aware, in the
                future. Stored in UTC.
            minutes: How long it lasts.
            location: Where; short free text that is scanned for identity
                like a note. A typed place wins over `online`.
            language: The language of the e-mail, "en" or "tr".
            now: The current time; replaced in tests.
            online: With no place typed, make a new online meeting address
                for this invitation.
            posting_id: The posting the candidate is invited for; kept so
                the interview can say what it is for. Not checked here:
                the postings live in the work database (the API checks).

        Raises:
            ApprovalError: For an unknown action, reason, language or
                candidate, a time in the past or without a timezone, a
                length out of range, or a text that is empty, too long or
                looks like identity. The refusal is written down.
        """
        with self.recorded("request", None, pseudonym):
            return self._request(
                pseudonym,
                action,
                requested_by,
                reason,
                starts_at,
                minutes,
                location,
                language,
                now,
                online,
                posting_id,
            )

    def request_change(
        self,
        interview_id: int,
        action: str,
        requested_by: str,
        starts_at: datetime | None = None,
        minutes: int | None = None,
        location: str | None = None,
        now: datetime | None = None,
        online: bool = False,
    ) -> Request:
        """Ask for approval to move or to cancel a sent invitation.

        The rules are those of `_request_change`; a refusal is written down.
        """
        with self.recorded(
            "request_change", interview_id, self.pseudonym_of(interview_id)
        ):
            return self._request_change(
                interview_id,
                action,
                requested_by,
                starts_at,
                minutes,
                location,
                now,
                online,
            )

    def revise(
        self,
        request_id: int,
        requested_by: str,
        starts_at: datetime,
        minutes: int,
        location: str = "",
        now: datetime | None = None,
        online: bool = False,
    ) -> Request:
        """Change the time, length or place of an invitation that waits.

        The waiting request is not written over: what an approver may have
        read stays as it was. It is closed (rejected, by the person who
        edits, with a note that names the new request) and a new request
        with the same candidate, reason, language and posting waits in its
        place. The new time is checked like any other, its own old time
        aside. Only an invitation that waits for a decision can be edited.

        Raises:
            NotFoundError: If there is no such request.
            StateError: If it is not an invitation or no longer waits.
            ApprovalError: For a time, length or place that is refused, or
                a name of the editor that is not allowed. The refusal is
                written down.
        """
        with self.recorded(
            "revise", request_id, self.pseudonym_of(request_id)
        ):
            return self._revise(
                request_id,
                requested_by,
                starts_at,
                minutes,
                location,
                now,
                online,
            )

    def _revise(
        self,
        request_id: int,
        requested_by: str,
        starts_at: datetime,
        minutes: int,
        location: str,
        now: datetime | None,
        online: bool,
    ) -> Request:
        """Close a waiting invitation and ask again with the new values."""
        editor = clean_text("requested_by", requested_by)
        # The check, the close and the add are one step, as in `_request`:
        # a decision or another edit cannot slip in between.
        with self.store.lock:
            old = self.log.get(request_id)
            if old is None:
                raise NotFoundError(f"no request {request_id}")
            if old.action != "invitation" or old.parent_id is not None:
                raise StateError(f"request {request_id} is not an invitation")
            if old.status != "pending":
                raise StateError(
                    f"request {request_id} is {old.status}: only a waiting "
                    "invitation can be edited"
                )
            self.check_slot(
                starts_at, minutes, location, now, skip_chain=old.id
            )
            made = self.log.add(
                old.pseudonym,
                old.action,
                editor,
                old.reason,
                starts_at.astimezone(UTC).isoformat(),
                minutes,
                choose_place(location, online, old.location, old.reason),
                old.language,
                posting_id=old.posting_id,
            )
            self.log.decide(
                old.id, "rejected", editor, EDITED_NOTE.format(made.id)
            )
            return made

    def decide(
        self,
        request_id: int,
        decided_by: str,
        approve: bool,
        note: str = "",
    ) -> Request:
        """Approve or reject a pending request.

        Raises:
            ApprovalError: If the request does not exist, was already
                decided, or the approver or note is not allowed. The
                refusal is written down.
        """
        with self.recorded(
            "decide", request_id, self.pseudonym_of(request_id)
        ):
            return self._decide(request_id, decided_by, approve, note)

    def carry_out(
        self,
        request_id: int,
        action: Callable[[Request, IdentityRecord], None],
        now: datetime | None = None,
    ) -> Request:
        """Open the identity of an approved request for its action.

        See `_carry_out` for the rules; a refusal is written down.
        """
        with self.recorded(
            "carry_out", request_id, self.pseudonym_of(request_id)
        ):
            return self._carry_out(request_id, action, now)

    def _request(
        self,
        pseudonym: str,
        action: str,
        requested_by: str,
        reason: str,
        starts_at: datetime,
        minutes: int = 45,
        location: str = "",
        language: str = "en",
        now: datetime | None = None,
        online: bool = False,
        posting_id: str | None = None,
    ) -> Request:
        """Ask for approval of an invitation to a candidate.

        Args:
            pseudonym: The candidate.
            action: What is asked for; one of ACTIONS.
            requested_by: Who asks (a person or "agent").
            reason: One of REASONS.
            starts_at: When the meeting starts; timezone-aware, in the
                future. Stored in UTC.
            minutes: How long it lasts.
            location: Where; short free text that is scanned for identity
                like a note. A typed place wins over `online`.
            language: The language of the e-mail, "en" or "tr".
            now: The current time; replaced in tests.
            online: With no place typed, make a new online meeting address
                for this invitation.
            posting_id: The posting the candidate is invited for; kept so
                the interview can say what it is for. Not checked here:
                the postings live in the work database (the API checks).

        Raises:
            ApprovalError: For an unknown action, reason, language or
                candidate, a time in the past or without a timezone, a
                length out of range, or a text that is empty, too long or
                looks like identity.
        """
        if action not in ACTIONS:
            raise ApprovalError(f"unknown action: {action}")
        if action != "invitation":
            raise ApprovalError(
                f"{action} changes a sent invitation: use request_change"
            )
        if reason not in REASONS:
            raise ApprovalError(f"unknown reason: choose one of {REASONS}")
        if language not in LANGUAGES:
            raise ApprovalError(f"unknown language: choose one of {LANGUAGES}")
        # The check and the add are one step: two callers asking for the
        # same hour at once must not both pass the check (found by the red
        # team of 2026-11-20: two of six got the hour).
        with self.store.lock:
            self.check_slot(starts_at, minutes, location, now)
            if not self.store.has(pseudonym):
                raise ApprovalError("no candidate has this pseudonym")
            return self.log.add(
                pseudonym,
                action,
                clean_text("requested_by", requested_by),
                reason,
                starts_at.astimezone(UTC).isoformat(),
                minutes,
                choose_place(location, online, reason=reason),
                language,
                posting_id=posting_id,
            )

    def busy(self, skip_chain: int | None = None) -> list[Busy]:
        """List the stretches of time that interviews hold.

        An invitation holds its time from the moment it is asked for (a
        waiting one counts: someone may approve it) until it is rejected or
        the interview is cancelled. A reschedule that waits holds its new
        time as well as the old one. The interviews are those of one
        recruiter: two cannot run at the same time.

        Args:
            skip_chain: The number of an interview to leave out, so it can
                be moved over its own time.
        """
        groups: dict[int, list[Request]] = {}
        for each in self.log.all():
            groups.setdefault(each.parent_id or each.id, []).append(each)
        held: list[Busy] = []
        for root, chain in groups.items():
            first = chain[0]
            if (
                root == skip_chain
                or first.action != "invitation"
                or first.status == "rejected"
            ):
                continue
            current, waiting, cancelled = first, [], False
            for each in chain[1:]:
                if each.status == "rejected":
                    continue
                done = each.completed_at is not None
                if each.action == "cancel":
                    cancelled = cancelled or done
                elif done:
                    current = each
                else:
                    waiting.append(each)
            if cancelled:
                continue
            for each in (current, *waiting):
                start = datetime.fromisoformat(each.starts_at)
                held.append(
                    Busy(
                        first.pseudonym,
                        start,
                        start + timedelta(minutes=each.minutes),
                    )
                )
        return held

    def clash(
        self,
        starts_at: datetime,
        minutes: int,
        skip_chain: int | None = None,
        held: list[Busy] | None = None,
    ) -> Busy | None:
        """Return an interview that holds part of the time, or None."""
        end = starts_at + timedelta(minutes=minutes)
        for each in self.busy(skip_chain) if held is None else held:
            if starts_at < each.end and end > each.start:
                return each
        return None

    def suggest(
        self,
        starts_at: datetime,
        minutes: int,
        skip_chain: int | None = None,
        now: datetime | None = None,
        not_before: datetime | None = None,
    ) -> datetime | None:
        """Find the free time nearest to a wanted start.

        The wanted time itself when it fits. Otherwise a start on the
        quarter-hour grid that is in the future, inside the working day,
        clear of the lunch break, on a working day and clear of the other
        interviews. Which one depends on why the wanted time does not fit:

        - It is a good time that another interview holds: the nearest free
          start before or after it (the later one when both are as close),
          that is, the gap on either side.
        - It breaks the hours (it runs into lunch or past closing, it is
          before the day starts, or it is a day off or a holiday): the
          next free start after it, so the meeting moves to the afternoon
          or to the next working day, never back.

        A wanted time that is already past is looked for from now on. With
        `not_before` nothing earlier than that is given (for example three
        days from now for a new invitation), and a wanted time before it is
        looked for from it on.

        Returns None when nothing within SUGGEST_DAYS days fits.
        """
        moment = now or datetime.now(UTC)
        # Not before now, and not before the wanted notice either.
        earliest = max(moment + timedelta(seconds=1), not_before or moment)
        plan = self.schedule  # read once: every candidate is checked on it
        if starts_at < earliest:
            # Looked for from the earliest time on, on the quarter hour.
            starts_at = grid_up(plan.local(earliest)).astimezone(UTC)
        held = self.busy(skip_chain)
        if self._fits(plan, starts_at, minutes, earliest, held):
            return starts_at
        local = plan.local(starts_at).replace(second=0, microsecond=0)
        step = timedelta(minutes=SUGGEST_STEP)
        back = local - timedelta(minutes=local.minute % SUGGEST_STEP)
        ahead = back if back == local else back + step
        # Only forward when the hours are what is wrong with the wanted time.
        forward_only = plan.problem(starts_at, minutes) is not None
        for k in range(SUGGEST_DAYS * 24 * 60 // SUGGEST_STEP):
            earlier, later = back - k * step, ahead + k * step
            if self._fits(plan, later, minutes, earliest, held):
                return later.astimezone(UTC)
            if not forward_only and self._fits(
                plan, earlier, minutes, earliest, held
            ):
                return earlier.astimezone(UTC)
        return None

    def _fits(
        self,
        plan: Schedule,
        candidate: datetime,
        minutes: int,
        earliest: datetime,
        held: list[Busy],
    ) -> bool:
        """Say whether a start is not too early, in the hours and free."""
        return (
            candidate >= earliest
            and plan.problem(candidate, minutes) is None
            and self.clash(candidate, minutes, held=held) is None
        )

    def check_slot(
        self,
        starts_at: datetime,
        minutes: int,
        location: str,
        now: datetime | None = None,
        skip_chain: int | None = None,
    ) -> None:
        """Refuse a meeting time, length or place that makes no sense.

        The time must be in the future, inside the working day, clear of
        the lunch break (see Schedule) and clear of the other interviews
        (`skip_chain` is the interview being moved, which may keep its own
        time).
        """
        if starts_at.tzinfo is None:
            raise ApprovalError("starts_at needs a timezone")
        if starts_at <= (now or datetime.now(UTC)):
            raise ApprovalError("starts_at is in the past")
        if not MIN_MINUTES <= minutes <= MAX_MINUTES:
            raise ApprovalError(
                f"minutes must be from {MIN_MINUTES} to {MAX_MINUTES}"
            )
        if len(location.strip()) > MAX_LOCATION:
            raise ApprovalError(f"location is longer than {MAX_LOCATION}")
        problem = self.schedule.problem(starts_at, minutes)
        if problem:
            raise ApprovalError(problem)
        other = self.clash(starts_at, minutes, skip_chain)
        if other:
            plan = self.schedule
            first, last = plan.local(other.start), plan.local(other.end)
            raise ApprovalError(
                "the meeting overlaps another interview "
                f"({other.pseudonym} {first:%H:%M}-{last:%H:%M})"
            )

    def interview_of(
        self, chain: list[Request], erased: frozenset[str] | None = None
    ) -> Interview | None:
        """Work out an interview from an invitation and its changes.

        Returns None when there is no request, or the first is not an
        invitation that was sent: a meeting nobody was told about is not an
        interview yet. An interview of a candidate whose identity was
        erased is cancelled: nobody can be told of a change any more, and
        the meeting will not take place (no e-mail is sent for it, the
        address is gone).

        Args:
            chain: The invitation and its changes, oldest first.
            erased: The pseudonyms whose identity was erased; read from
                the store when not given.
        """
        if not chain:
            return None
        first = chain[0]
        if first.action != "invitation" or first.completed_at is None:
            return None
        if erased is None:
            erased = self.store.erased_identities()
        current, state, changes, open_change = first, "scheduled", 0, None
        if first.pseudonym in erased:
            state = "cancelled"
        for each in chain[1:]:
            if each.status == "rejected":
                continue
            if each.completed_at is None:
                open_change = each
                continue
            changes += 1
            if each.action == "cancel":
                state = "cancelled"
            else:
                current = each
        return Interview(
            first.id,
            first.pseudonym,
            first.reason,
            first.language,
            current.starts_at,
            current.minutes,
            current.location,
            state,
            changes,
            first.completed_at,
            open_change,
            first.posting_id,
        )

    def interviews(self) -> list[Interview]:
        """List the sent invitations as interviews, soonest meeting first."""
        groups: dict[int, list[Request]] = {}
        for each in self.log.all():
            groups.setdefault(each.parent_id or each.id, []).append(each)
        erased = self.store.erased_identities()
        found = [self.interview_of(chain, erased) for chain in groups.values()]
        return sorted(
            (i for i in found if i is not None),
            key=lambda i: datetime.fromisoformat(i.starts_at),
        )

    def shown_names(self, shown_to: str) -> list[ShownName]:
        """Return the names of the candidates of the scheduled interviews.

        Only a sent invitation that was not cancelled gives a name, and only
        the name: each is written to the store's `shown` table with the
        role it is shown to and the invitation's number.

        Args:
            shown_to: The role that looks (the API checks it is one).

        Raises:
            ApprovalError: If the person's name is empty or looks like
                identity.
        """
        person = clean_text("shown_to", shown_to)
        live = [i for i in self.interviews() if i.state == "scheduled"]
        names = self.store.show_names(
            [(i.pseudonym, i.id) for i in live], person
        )
        return [
            ShownName(i.id, i.pseudonym, names[i.pseudonym])
            for i in live
            if i.pseudonym in names
        ]

    def interview(self, interview_id: int) -> Interview:
        """Return one interview.

        Raises:
            NotFoundError: If there is no sent invitation with this number.
        """
        found = self.interview_of(self.log.chain(interview_id))
        if found is None or found.id != interview_id:
            raise NotFoundError(f"no interview {interview_id}")
        return found

    def sequence(self, request: Request) -> int:
        """Return the revision number of a request in its calendar entry.

        It is the number of requests of the same interview that were carried
        out before this one: 0 for the invitation, 1 for its first change,
        and so on, as the SEQUENCE of a calendar file must grow.
        """
        root = request.parent_id or request.id
        return sum(
            1
            for each in self.log.chain(root)
            if each.id < request.id and each.completed_at is not None
        )

    def host_link(
        self, interview_id: int, now: datetime | None = None
    ) -> HostLink:
        """Make the link that opens the room of an interview as its host.

        The token in it makes the person a moderator (the candidate's does
        not) and is made again at every call, never stored. Opening the room
        opens no identity: the token holds none.

        Raises:
            NotFoundError: If there is no sent invitation with this number.
            StateError: If the interview is cancelled, its place is not a
                room on our own server (a typed place, an older public
                address, or the meeting server is not set), or the meeting
                is already over.
        """
        found = self.interview(interview_id)
        if found.state == "cancelled":
            raise StateError(f"interview {interview_id} is cancelled")
        if not meeting.on_server(found.location):
            raise StateError(
                f"interview {interview_id} has no room on our own meeting "
                "server"
            )
        opens, closes = meeting.window(found)
        if (now or datetime.now(UTC)) > closes:
            raise StateError(
                f"interview {interview_id} is over: its link no longer works"
            )
        return HostLink(meeting.link_for(found, moderator=True), opens, closes)

    def join_link(self, code: str, now: datetime | None = None) -> str:
        """Give the long link a candidate's short code opens.

        The code is that of an invitation or of a move. It opens only while
        that request is the latest one carried out for its interview: a
        move replaces the link of the invitation (the earlier room is not
        for this meeting any more), and a cancel ends them all. The long
        link is made when the code is opened and never stored.

        Raises:
            NotFoundError: If the code is wrong or its request was not sent.
            LinkNotYetError: Before the room opens (15 minutes before).
            LinkGoneError: If the link was replaced, the interview is
                cancelled, the meeting is over, or its place is not a room
                on our own meeting server.
        """
        number = meeting.request_of(code)
        request = self.log.get(number) if number is not None else None
        if request is None or request.completed_at is None:
            raise NotFoundError("no such link")
        root = request.parent_id or request.id
        sent = [
            each
            for each in self.log.chain(root)
            if each.completed_at is not None
        ]
        if sent[-1].id != request.id:
            raise LinkGoneError("this link was replaced by a newer one")
        found = self.interview(root)
        if found.state == "cancelled":
            raise LinkGoneError("the interview is cancelled")
        if not meeting.on_server(found.location):
            raise LinkGoneError("the interview has no room on our server")
        opens, closes = meeting.window(found)
        moment = now or datetime.now(UTC)
        if moment < opens:
            raise LinkNotYetError("the room is not open yet")
        if moment > closes:
            raise LinkGoneError("the interview is over")
        return meeting.link_for(found, moderator=False)

    def _request_change(
        self,
        interview_id: int,
        action: str,
        requested_by: str,
        starts_at: datetime | None = None,
        minutes: int | None = None,
        location: str | None = None,
        now: datetime | None = None,
        online: bool = False,
    ) -> Request:
        """Ask for approval to move or to cancel a sent invitation.

        A change is an irreversible action like the invitation (the
        candidate gets a new e-mail and calendar file), so it waits for a
        decision like any request. The reason and the language are those of
        the invitation. A cancel keeps the meeting time of the interview.

        Args:
            interview_id: The number of the sent invitation.
            action: "reschedule" or "cancel".
            requested_by: Who asks.
            starts_at: The new start (reschedule only); timezone-aware, in
                the future.
            minutes: The new length (reschedule only).
            location: The new place (reschedule only); typed text wins
                over `online`.
            now: The current time; replaced in tests.
            online: With no place typed, make a new online meeting address
                for the move; the earlier address is left out of the new
                e-mail (reschedule only).

        Raises:
            ApprovalError: For an unknown action, an interview that does
                not exist, is cancelled, has a change waiting or (for a
                cancel) has already started, a reschedule that changes
                nothing, or a time, length or place that is not allowed.
        """
        if action not in CHANGES:
            raise ApprovalError(f"unknown action: {action}")
        # One change of an interview may wait at a time: the check and the
        # add are one step, or a cancel and a move racing each other both
        # get in.
        with self.store.lock:
            found = self.interview(interview_id)
            if found.state == "cancelled":
                raise StateError(f"interview {interview_id} is cancelled")
            if found.open_change is not None:
                raise StateError(
                    f"interview {interview_id} already has a change waiting"
                )
            moment = datetime.now(UTC) if now is None else now
            if action == "cancel":
                if datetime.fromisoformat(found.starts_at) <= moment:
                    raise StateError(
                        f"interview {interview_id} has already started"
                    )
                new = (found.starts_at, found.minutes, found.location)
            else:
                if starts_at is None or minutes is None or location is None:
                    raise ApprovalError(
                        "a reschedule needs starts_at, minutes and location"
                    )
                self.check_slot(
                    starts_at,
                    minutes,
                    location,
                    moment,
                    skip_chain=interview_id,
                )
                new = (
                    starts_at.astimezone(UTC).isoformat(),
                    minutes,
                    choose_place(
                        location, online, found.location, found.reason
                    ),
                )
                if new == (found.starts_at, found.minutes, found.location):
                    raise ApprovalError("nothing would change")
            return self.log.add(
                found.pseudonym,
                action,
                clean_text("requested_by", requested_by),
                found.reason,
                *new,
                found.language,
                parent_id=interview_id,
            )

    def get(self, request_id: int) -> Request:
        """Return a request.

        Raises:
            ApprovalError: If there is no such request.
        """
        found = self.log.get(request_id)
        if found is None:
            raise NotFoundError(f"no request {request_id}")
        return found

    def pending(self) -> list[Request]:
        """List the requests that wait for a decision."""
        return self.log.pending()

    def _decide(
        self,
        request_id: int,
        decided_by: str,
        approve: bool,
        note: str = "",
    ) -> Request:
        """Approve or reject a pending request.

        Raises:
            ApprovalError: If the request does not exist, was already
                decided, or the approver or note is not allowed.
        """
        asked = self.get(request_id)
        who = clean_text("decided_by", decided_by)
        if who.casefold() == asked.requested_by.strip().casefold():
            raise StateError(
                "a request cannot be decided by whoever asked", "self-decision"
            )
        written = clean_text("note", note, required=False)
        if approve:
            self._check_hold(asked)
        status = "approved" if approve else "rejected"
        if not self.log.decide(request_id, status, who, written):
            raise StateError(
                f"request {request_id} was already decided", "already-decided"
            )
        return self.get(request_id)

    def _check_hold(self, request: Request) -> None:
        """Refuse an invitation while something waits for a person.

        Only the first invitation is held: a move or a cancel is about a
        meeting the candidate already knows of.
        """
        if request.action != "invitation":
            return
        why = self.hold(request.pseudonym)
        if why:
            raise StateError(why, "years-unchecked")

    def _carry_out(
        self,
        request_id: int,
        action: Callable[[Request, IdentityRecord], None],
        now: datetime | None = None,
    ) -> Request:
        """Open the identity of an approved request for its action.

        The identity is handed to `action` and to nothing else. The
        request is taken first (so a second call, or a second caller
        racing the first, gets nothing), the opening is recorded in the
        store's audit table, and the action runs. If the action raises,
        the request is given back and the error goes on; if it returns,
        the request is complete and cannot be used again.

        Args:
            request_id: The approved request.
            action: What to do with the request and the identity, for
                example send the invitation.
            now: The current time; replaced in tests. An invitation or a
                move whose time has passed is not carried out: an approval
                does not keep (a cancel of a started meeting is refused
                when it is asked for, so it is not held to this).

        Raises:
            ApprovalError: If the request is not approved, or was already
                carried out or is being carried out.
        """
        found = self.get(request_id)
        if found.status != "approved":
            raise StateError(
                f"request {request_id} is {found.status}", "not-approved"
            )
        # Again at the send: the pool may have been judged since the approval.
        self._check_hold(found)
        moment = datetime.now(UTC) if now is None else now
        if found.decided_at is not None and moment.timestamp() > (
            found.decided_at + config.APPROVAL_VALID_DAYS * 86400
        ):
            raise StateError(
                f"the approval of request {request_id} has expired: ask "
                "again and have it approved again",
                "expired",
            )
        if found.action != "cancel" and (
            datetime.fromisoformat(found.starts_at) <= moment
        ):
            raise StateError(
                f"request {request_id} names a time that has passed",
                "time-passed",
            )
        if not self.log.claim(request_id):
            raise StateError(
                f"request {request_id} was already used", "already-used"
            )
        try:
            grant = RevealGrant(
                approved_by=found.decided_by or "",
                reason=f"approval {request_id}: {found.action}: "
                f"{found.reason}",
            )
            action(found, self.store.reveal(found.pseudonym, grant))
        except IdentityStoreError as error:
            self.log.release(request_id)
            # The identity is gone for good: no open request of this
            # candidate can ever be carried out, so all are closed, as an
            # erasure closes them (one asked after the erasure was not).
            self.log.close_open(
                found.pseudonym, "system", "the candidate was erased"
            )
            raise StateError(
                f"the candidate of request {request_id} no longer exists",
                "erased",
            ) from error
        except BaseException:
            self.log.release(request_id)
            raise
        self.log.complete(request_id)
        return self.get(request_id)

    def erase_candidate(
        self, pseudonym: str, erased_by: str, identity: bool = True
    ) -> "Erased":
        """Erase what the approval side holds of a candidate.

        With `identity` true the identity record is deleted and every
        request of the candidate that was not carried out is closed (it
        could never open an identity again). The requests that were
        carried out and the openings stay on their tables: that is the
        history of what was done, and it holds no identity value. In
        both cases the erasure is written to its own table. The CV and
        its judgements are the repository's (the API removes them).

        Raises:
            ApprovalError: If the person's label is not allowed.
        """
        who = clean_text("erased_by", erased_by)
        with self.recorded("erase", None, pseudonym):
            with self.store.lock:
                closed = (
                    self.log.close_open(
                        pseudonym, "system", "the candidate was erased"
                    )
                    if identity
                    else 0
                )
                removed = self.store.erase(
                    pseudonym,
                    who,
                    "cv and identity" if identity else "cv",
                    identity,
                )
        return Erased(removed, closed)


@dataclass(frozen=True)
class Erased:
    """What an erasure removed on the approval side."""

    identity_removed: bool
    requests_closed: int
