"""The record of approval requests and decisions.

One table, `approval`, in the encrypted identity database (the store's own
connection and lock), so a request, its decision and the opening that
followed can be read together and survive a restart. Rows hold the
pseudonym, the action, who asked, who decided and the reasons: no identity
value (the service refuses free text that looks like one).

This module does no checking of who may do what; that is the service's
job (src/approval/service.py). It only stores and reads.
"""

import time
from dataclasses import dataclass

from src.identity.store import IdentityStore

SCHEMA = (
    "CREATE TABLE IF NOT EXISTS approval ("
    "id INTEGER PRIMARY KEY AUTOINCREMENT, pseudonym TEXT, action TEXT, "
    "requested_by TEXT, reason TEXT, requested_at REAL, status TEXT, "
    "decided_by TEXT, decided_at REAL, note TEXT, revealed_at REAL)"
)
COLUMNS = (
    "id, pseudonym, action, requested_by, reason, requested_at, status, "
    "decided_by, decided_at, note, revealed_at"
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
    # Set when the identity was opened for this approval; once only.
    revealed_at: float | None


class ApprovalLog:
    """Reads and writes the approval table of an open store."""

    def __init__(self, store: IdentityStore) -> None:
        """Create the table if it is new."""
        self.store = store
        with store.lock:
            store.connection.execute(SCHEMA)
            store.connection.commit()

    def add(
        self, pseudonym: str, action: str, requested_by: str, reason: str
    ) -> Request:
        """Write a new pending request and return it."""
        with self.store.lock:
            cursor = self.store.connection.execute(
                "INSERT INTO approval (pseudonym, action, requested_by, "
                "reason, requested_at, status) VALUES (?, ?, ?, ?, ?, "
                "'pending')",
                (pseudonym, action, requested_by, reason, time.time()),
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
                "decided_at = ?, note = ? WHERE id = ? AND "
                "status = 'pending'",
                (status, decided_by, time.time(), note, request_id),
            )
            self.store.connection.commit()
            return cursor.rowcount == 1

    def mark_revealed(self, request_id: int) -> bool:
        """Mark an approved request as used; False if it already was."""
        with self.store.lock:
            cursor = self.store.connection.execute(
                "UPDATE approval SET revealed_at = ? WHERE id = ? AND "
                "status = 'approved' AND revealed_at IS NULL",
                (time.time(), request_id),
            )
            self.store.connection.commit()
            return cursor.rowcount == 1
