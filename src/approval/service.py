"""The approval service: the only way from a pseudonym to an identity.

An irreversible action about a candidate (today: an invitation) goes
through three steps, each written down:

1. a request names the pseudonym, the action and a reason;
2. a person decides: approve or reject, with their name and a note;
3. only an approved request can open the identity, once, and the opening
   is written to the store's audit table with the approver and the reason.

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


class ApprovalError(Exception):
    """The request or decision is not allowed; the message says why."""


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
        self, pseudonym: str, action: str, requested_by: str, reason: str
    ) -> Request:
        """Ask for approval of an action about a candidate.

        Raises:
            ApprovalError: For an unknown action, reason or candidate, or
                a requester that is empty, too long or looks like identity.
        """
        if action not in ACTIONS:
            raise ApprovalError(f"unknown action: {action}")
        if reason not in REASONS:
            raise ApprovalError(f"unknown reason: choose one of {REASONS}")
        if not self.store.has(pseudonym):
            raise ApprovalError("no candidate has this pseudonym")
        return self.log.add(
            pseudonym,
            action,
            clean_text("requested_by", requested_by),
            reason,
        )

    def get(self, request_id: int) -> Request:
        """Return a request.

        Raises:
            ApprovalError: If there is no such request.
        """
        found = self.log.get(request_id)
        if found is None:
            raise ApprovalError(f"no request {request_id}")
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
            raise ApprovalError(f"request {request_id} was already decided")
        return self.get(request_id)

    def reveal(self, request_id: int) -> IdentityRecord:
        """Open the identity behind an approved request, once.

        The opening is recorded in the store's audit table with the
        approver and the request. The request is marked used before the
        store is opened, so a second call (or a second caller racing the
        first) gets nothing.

        Raises:
            ApprovalError: If the request is not approved or was already
                used.
        """
        found = self.get(request_id)
        if found.status != "approved":
            raise ApprovalError(f"request {request_id} is {found.status}")
        if not self.log.mark_revealed(request_id):
            raise ApprovalError(f"request {request_id} was already used")
        grant = RevealGrant(
            approved_by=found.decided_by or "",
            reason=f"approval {request_id}: {found.action}: {found.reason}",
        )
        return self.store.reveal(found.pseudonym, grant)
