"""The approval service: the only way from a pseudonym to an identity.

An irreversible action about a candidate (today: an invitation) goes
through three steps, each written down:

1. a request names the pseudonym, the action and a reason;
2. a person decides: approve or reject, with their name and a note;
3. only an approved request can open the identity, and only to carry out
   its action (`carry_out`): the identity goes to the action and nowhere
   else, and every opening is written to the store's audit table with the
   approver and the reason. A request is carried out once; if the action
   fails (the mail server is down) the request is given back and can be
   tried again, each try being its own audited opening.

Nothing else opens the identity: the agent and the MCP server do not
import this package or the store (a test checks it), a rejected, pending
or already used request opens nothing, and an opening is never made
without a `RevealGrant` that names an approver. The service does not
decide *who* a person is: whoever calls `decide` is taken as the approver
named; authenticating that person is the API's job (CITE-197).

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

from collections.abc import Callable
from datetime import UTC, datetime

from src.approval.log import ApprovalLog, Request
from src.identity import scan
from src.identity.detect import IdentityRecord
from src.identity.store import IdentityStore, RevealGrant

# What a request may ask for. A new action is a new entry and its own test.
ACTIONS = ("invitation",)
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
MAX_LOCATION = 120


class ApprovalError(Exception):
    """The request or decision is not allowed; the message says why."""


class NotFoundError(ApprovalError):
    """There is no such request."""


class StateError(ApprovalError):
    """The request is in a state that does not allow this step."""


def clean_text(label: str, value: str, required: bool = True) -> str:
    """Return a free-text field trimmed, or raise if it is not allowed."""
    text = value.strip()
    if required and not text:
        raise ApprovalError(f"{label} is required")
    if len(text) > MAX_TEXT:
        raise ApprovalError(f"{label} is longer than {MAX_TEXT} characters")
    kinds = scan.scan(text)
    if kinds:
        found = ", ".join(sorted(kinds))
        raise ApprovalError(f"{label} looks like it holds identity ({found})")
    return text


class ApprovalService:
    """Requests, decisions and approved openings over one identity store."""

    def __init__(self, store: IdentityStore) -> None:
        """Keep the store and make sure the approval table exists."""
        self.store = store
        self.log = ApprovalLog(store)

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
            location: Where, or a meeting link; short free text that is
                scanned for identity like a note.
            language: The language of the e-mail, "en" or "tr".
            now: The current time; replaced in tests.

        Raises:
            ApprovalError: For an unknown action, reason, language or
                candidate, a time in the past or without a timezone, a
                length out of range, or a text that is empty, too long or
                looks like identity.
        """
        if action not in ACTIONS:
            raise ApprovalError(f"unknown action: {action}")
        if reason not in REASONS:
            raise ApprovalError(f"unknown reason: choose one of {REASONS}")
        if language not in LANGUAGES:
            raise ApprovalError(f"unknown language: choose one of {LANGUAGES}")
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
        if not self.store.has(pseudonym):
            raise ApprovalError("no candidate has this pseudonym")
        return self.log.add(
            pseudonym,
            action,
            clean_text("requested_by", requested_by),
            reason,
            starts_at.astimezone(UTC).isoformat(),
            minutes,
            clean_text("location", location, required=False),
            language,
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
                decided, or the approver or note is not allowed.
        """
        self.get(request_id)
        who = clean_text("decided_by", decided_by)
        written = clean_text("note", note, required=False)
        status = "approved" if approve else "rejected"
        if not self.log.decide(request_id, status, who, written):
            raise StateError(f"request {request_id} was already decided")
        return self.get(request_id)

    def carry_out(
        self,
        request_id: int,
        action: Callable[[Request, IdentityRecord], None],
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

        Raises:
            ApprovalError: If the request is not approved, or was already
                carried out or is being carried out.
        """
        found = self.get(request_id)
        if found.status != "approved":
            raise StateError(f"request {request_id} is {found.status}")
        if not self.log.claim(request_id):
            raise StateError(f"request {request_id} was already used")
        try:
            grant = RevealGrant(
                approved_by=found.decided_by or "",
                reason=f"approval {request_id}: {found.action}: "
                f"{found.reason}",
            )
            action(found, self.store.reveal(found.pseudonym, grant))
        except BaseException:
            self.log.release(request_id)
            raise
        self.log.complete(request_id)
        return self.get(request_id)
