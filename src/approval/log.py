"""The record of approval requests and decisions.

One table, `approval`, in the encrypted identity database (the store's own
connection and lock), so a request, its decision and the opening that
followed can be read together and survive a restart. Rows hold the
pseudonym, the action, who asked, who decided and the reasons: no identity
value (the service refuses free text that looks like one).

This module does no checking of who may do what; that is the service's
job (src/approval/service.py). It only stores and reads.

The times of a request are never written out of the order of its steps. A
wall clock can step back (seen on 2026-11-26 under WSL2: about 1.2 s, 17
times in nine minutes), and the audit would then report an action carried
out before its approval. The code knows the order, so a decision is written
no earlier than the request, a claim no earlier than the decision and a
completion no earlier than the claim. A time may then be the earlier step's
and not what the clock said at that moment.
"""

import re
import time
from dataclasses import dataclass

import config
from src.identity.store import IdentityStore

SCHEMA = (
    "CREATE TABLE IF NOT EXISTS approval ("
    "id INTEGER PRIMARY KEY AUTOINCREMENT, pseudonym TEXT, action TEXT, "
    "requested_by TEXT, reason TEXT, requested_at REAL, status TEXT, "
    "decided_by TEXT, decided_at REAL, note TEXT, claimed_at REAL, "
    "completed_at REAL, starts_at TEXT, minutes INTEGER, location TEXT, "
    "language TEXT, parent_id INTEGER, posting_id TEXT)"
)
REFUSAL_SCHEMA = (
    "CREATE TABLE IF NOT EXISTS refusal ("
    "id INTEGER PRIMARY KEY AUTOINCREMENT, at REAL, step TEXT, "
    "code TEXT, request_id INTEGER, pseudonym TEXT)"
)
# Only a value of this shape is written as a pseudonym: the attempt may
# have typed anything in its place.
PSEUDONYM_SHAPE = re.compile(r"^C-[0-9A-F]{8}$")
COLUMNS = (
    "id, pseudonym, action, requested_by, reason, requested_at, status, "
    "decided_by, decided_at, note, claimed_at, completed_at, starts_at, "
    "minutes, location, language, parent_id, posting_id"
)


@dataclass(frozen=True)
class Request:
    """One request for approval and what became of it."""

    id: int
    pseudonym: str
    action: str
    requested_by: str
    reason: str
    requested_at: float
    # "pending", "approved" or "rejected".
    status: str
    decided_by: str | None
    decided_at: float | None
    note: str | None
    # Set while an approved action holds the request (the identity is
    # open to it), and cleared if the action fails so it can be retried.
    claimed_at: float | None
    # Set when the action was carried out; a request is carried out once.
    completed_at: float | None
    # What the invitation says: when (UTC, ISO 8601), how long, where, and
    # in which language of the e-mail.
    starts_at: str
    minutes: int
    location: str
    language: str
    # For a change (a reschedule or a cancel): the number of the invitation
    # it changes, which is also the number in the calendar UID. None for an
    # invitation itself.
    parent_id: int | None = None
    # For an invitation: the posting the candidate is invited for, when the
    # request named one (None for a request made before it was kept, or by
    # hand without a posting). A change keeps its invitation's.
    posting_id: str | None = None


class ApprovalLog:
    """Reads and writes the approval table of an open store."""

    def __init__(self, store: IdentityStore) -> None:
        """Create the table if it is new."""
        self.store = store
        with store.lock:
            store.connection.execute(SCHEMA)
            # A store made before changes existed has no parent_id, and one
            # made before 2026-12-06 has no posting_id.
            columns = {
                row[1]
                for row in store.connection.execute(
                    "PRAGMA table_info(approval)"
                )
            }
            store.connection.execute(REFUSAL_SCHEMA)
            if "parent_id" not in columns:
                store.connection.execute(
                    "ALTER TABLE approval ADD COLUMN parent_id INTEGER"
                )
            if "posting_id" not in columns:
                store.connection.execute(
                    "ALTER TABLE approval ADD COLUMN posting_id TEXT"
                )
            store.connection.commit()

    def add(
        self,
        pseudonym: str,
        action: str,
        requested_by: str,
        reason: str,
        starts_at: str,
        minutes: int,
        location: str,
        language: str,
        parent_id: int | None = None,
        posting_id: str | None = None,
    ) -> Request:
        """Write a new pending request and return it."""
        with self.store.lock:
            cursor = self.store.connection.execute(
                "INSERT INTO approval (pseudonym, action, requested_by, "
                "reason, requested_at, status, starts_at, minutes, "
                "location, language, parent_id, posting_id) VALUES (?, ?, ?, "
                "?, ?, 'pending', ?, ?, ?, ?, ?, ?)",
                (
                    pseudonym,
                    action,
                    requested_by,
                    reason,
                    time.time(),
                    starts_at,
                    minutes,
                    location,
                    language,
                    parent_id,
                    posting_id,
                ),
            )
            self.store.connection.commit()
            return self.get(cursor.lastrowid)

    def get(self, request_id: int) -> Request | None:
        """Return one request, or None."""
        with self.store.lock:
            row = self.store.connection.execute(
                f"SELECT {COLUMNS} FROM approval WHERE id = ?", (request_id,)
            ).fetchone()
        return Request(*row) if row else None

    def all(self) -> list[Request]:
        """List every request, oldest first."""
        with self.store.lock:
            rows = self.store.connection.execute(
                f"SELECT {COLUMNS} FROM approval ORDER BY id"
            ).fetchall()
        return [Request(*row) for row in rows]

    def chain(self, interview_id: int) -> list[Request]:
        """List an invitation and the changes made to it, oldest first."""
        with self.store.lock:
            rows = self.store.connection.execute(
                f"SELECT {COLUMNS} FROM approval WHERE id = ? OR "
                "parent_id = ? ORDER BY id",
                (interview_id, interview_id),
            ).fetchall()
        return [Request(*row) for row in rows]

    def pending(self) -> list[Request]:
        """List the requests that wait for a decision, oldest first."""
        with self.store.lock:
            rows = self.store.connection.execute(
                f"SELECT {COLUMNS} FROM approval WHERE status = 'pending' "
                "ORDER BY id"
            ).fetchall()
        return [Request(*row) for row in rows]

    def decide(
        self, request_id: int, status: str, decided_by: str, note: str
    ) -> bool:
        """Record a decision on a pending request; False if none was open.

        The update only matches a request that is still pending, so two
        decisions racing for one request cannot both win.
        """
        with self.store.lock:
            cursor = self.store.connection.execute(
                "UPDATE approval SET status = ?, decided_by = ?, "
                "decided_at = MAX(?, requested_at), note = ? "
                "WHERE id = ? AND status = 'pending'",
                (status, decided_by, time.time(), note, request_id),
            )
            self.store.connection.commit()
            return cursor.rowcount == 1

    def claim(self, request_id: int) -> bool:
        """Take an approved, unused request; False if it cannot be taken.

        One update does the check and the taking, so two callers racing for
        the same request cannot both get it.
        """
        with self.store.lock:
            cursor = self.store.connection.execute(
                "UPDATE approval SET claimed_at = MAX(?, decided_at) "
                "WHERE id = ? AND status = 'approved' AND "
                "claimed_at IS NULL AND completed_at IS NULL",
                (time.time(), request_id),
            )
            self.store.connection.commit()
            return cursor.rowcount == 1

    def release(self, request_id: int) -> None:
        """Give a claimed request back after its action failed."""
        with self.store.lock:
            self.store.connection.execute(
                "UPDATE approval SET claimed_at = NULL WHERE id = ? AND "
                "completed_at IS NULL",
                (request_id,),
            )
            self.store.connection.commit()

    def complete(self, request_id: int) -> None:
        """Mark the action of a request as carried out."""
        with self.store.lock:
            self.store.connection.execute(
                "UPDATE approval SET completed_at = "
                "MAX(?, COALESCE(claimed_at, decided_at, requested_at)) "
                "WHERE id = ?",
                (time.time(), request_id),
            )
            self.store.connection.commit()

    def refuse(
        self,
        step: str,
        code: str,
        request_id: int | None,
        pseudonym: str,
    ) -> None:
        """Write down a refused step: what, why (a code), which request.

        The row holds the step, the code, the request number and, when it
        has the shape of one, the pseudonym; no typed text, so no identity
        value. A failure to write is not allowed to change the refusal
        (the caller refuses either way), and the table is kept to
        `config.REFUSAL_KEEP` rows.
        """
        shaped = pseudonym if PSEUDONYM_SHAPE.match(pseudonym) else ""
        try:
            with self.store.lock:
                self.store.connection.execute(
                    "INSERT INTO refusal (at, step, code, request_id, "
                    "pseudonym) VALUES (?, ?, ?, ?, ?)",
                    (time.time(), step, code, request_id, shaped),
                )
                self.store.connection.execute(
                    "DELETE FROM refusal WHERE id <= (SELECT MAX(id) FROM "
                    "refusal) - ?",
                    (config.REFUSAL_KEEP,),
                )
                self.store.connection.commit()
        except Exception:  # noqa: BLE001 - a record must not stop a refusal
            return

    def refusals(self) -> list[tuple[float, str, str, int | None, str]]:
        """List the refused steps: time, step, code, request, pseudonym."""
        with self.store.lock:
            rows = self.store.connection.execute(
                "SELECT at, step, code, request_id, pseudonym FROM refusal "
                "ORDER BY id"
            ).fetchall()
        return [tuple(row) for row in rows]

    def close_open(self, pseudonym: str, closed_by: str, note: str) -> int:
        """Reject every request of a candidate that was not carried out.

        Used when the candidate's data is erased: a request that waits, or
        was approved and not sent, can never open the identity again, so it
        is closed and says why. The requests that were carried out stay as
        they are (the history of what was done). Returns how many.
        """
        with self.store.lock:
            cursor = self.store.connection.execute(
                "UPDATE approval SET status = 'rejected', decided_by = ?, "
                "decided_at = MAX(?, requested_at), note = ? "
                "WHERE pseudonym = ? AND "
                "completed_at IS NULL AND claimed_at IS NULL AND "
                "status IN ('pending', 'approved')",
                (closed_by, time.time(), note, pseudonym),
            )
            self.store.connection.commit()
            return cursor.rowcount
