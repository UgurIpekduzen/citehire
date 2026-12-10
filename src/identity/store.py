"""The encrypted identity store and the pseudonym mapping.

Names, e-mail addresses, phone numbers and links live here, in a
SQLCipher database, and nowhere else. The rest of the system holds a
pseudonym ("C-7F3A91BC") and the content without identity.

The pseudonym is random, not computed from the identity: a hash of a
name could be checked by anyone who guesses the name. Two records of the
same person get two pseudonyms; matching them is not done here.

Going from a pseudonym back to the identity needs a `RevealGrant`, which
says who approved it and why, and every such step is written to the audit
table (without any identity value). A name alone is shown on the screen of
the interviews (`show_names`) for candidates whose invitation was sent; each
showing is a row of the `shown` table with the invitation it rests on.
The approval service is the only caller meant to do either; a test checks
that no other package imports this module (CLAUDE.md, working rules 6 and
8).

The passphrase comes from the environment (config.identity_db_key). With
no passphrase, or a wrong one, the store does not open.
"""

import json
import secrets
import threading
import time
from dataclasses import dataclass
from pathlib import Path

import sqlcipher3

import config
from src import private_file
from src.identity.detect import IdentityRecord

PSEUDONYM_PREFIX = "C-"
PSEUDONYM_BYTES = 4
# A clash of two random pseudonyms is rare; a few retries are enough.
PSEUDONYM_ATTEMPTS = 10

SCHEMA = (
    "CREATE TABLE IF NOT EXISTS identity ("
    "pseudonym TEXT PRIMARY KEY, name TEXT, emails TEXT, phones TEXT, "
    "links TEXT)",
    "CREATE TABLE IF NOT EXISTS audit ("
    "at REAL, pseudonym TEXT, approved_by TEXT, reason TEXT)",
    # What was erased, never the identity itself. It is not the audit table:
    # that one holds openings, and every opening must point to an approval.
    "CREATE TABLE IF NOT EXISTS erasure ("
    "at REAL, pseudonym TEXT, erased_by TEXT, what TEXT)",
    # A name shown in a role on the screen of the interviews,
    # and the sent invitation that allows it. Not the audit table: a showing
    # gives a name only and carries nothing out.
    "CREATE TABLE IF NOT EXISTS shown ("
    "at REAL, pseudonym TEXT, shown_to TEXT, request_id INTEGER)",
)


class IdentityStoreError(Exception):
    """The store could not be opened or does not hold the record."""


@dataclass(frozen=True)
class RevealGrant:
    """Permission to open one identity: who approved it and why.

    Both fields are required, because an unrecorded opening is exactly
    what the audit table exists to prevent.
    """

    approved_by: str
    reason: str

    def __post_init__(self) -> None:
        """Refuse a grant with an empty field."""
        if not self.approved_by.strip() or not self.reason.strip():
            raise ValueError("a grant needs approved_by and a reason")


def quote_key(key: str) -> str:
    """Quote a passphrase for the PRAGMA key statement."""
    return "'" + key.replace("'", "''") + "'"


def comparable(record: IdentityRecord) -> tuple:
    """Return the values of a record in the form used to compare two."""
    return (
        record.name,
        tuple(sorted(e.casefold() for e in record.emails)),
        tuple(sorted(record.phones)),
        tuple(sorted(record.links)),
    )


class IdentityStore:
    """An open encrypted identity database."""

    def __init__(self, path: Path, key: str) -> None:
        """Open the database, creating it if it is new.

        Args:
            path: The database file.
            key: Its passphrase.

        Raises:
            IdentityStoreError: If the passphrase does not open the file.
        """
        path.parent.mkdir(parents=True, exist_ok=True)
        private_file.prepare(path)
        # The API runs its handlers on worker threads, so the connection
        # is shared between threads and every use of it takes the lock.
        self.lock = threading.RLock()
        self.connection = sqlcipher3.connect(
            str(path), check_same_thread=False
        )
        self.connection.execute(f"PRAGMA key = {quote_key(key)}")
        try:
            for statement in SCHEMA:
                self.connection.execute(statement)
            self.connection.commit()
        # With a wrong passphrase sqlcipher3 0.6.0 (SQLCipher 4.12.0) failed
        # the first page check with MemoryError, 0.6.5 (4.20.0) fails with
        # DatabaseError; both mean "did not open".
        except (sqlcipher3.DatabaseError, MemoryError) as error:
            self.connection.close()
            raise IdentityStoreError(
                "the identity store did not open: wrong passphrase or not "
                "an identity store"
            ) from error

    @classmethod
    def open_default(cls) -> "IdentityStore":
        """Open the store at the configured path with the configured key.

        Raises:
            config.ConfigError: If the passphrase is missing or too short.
            IdentityStoreError: If it does not open the file.
        """
        return cls(config.IDENTITY_DB_PATH, config.identity_db_key())

    def close(self) -> None:
        """Close the database."""
        self.connection.close()

    def __enter__(self) -> "IdentityStore":
        """Use the store in a with block."""
        return self

    def __exit__(self, *exc_info: object) -> None:
        """Close the store at the end of the with block."""
        self.close()

    def new_pseudonym(self) -> str:
        """Draw a random pseudonym that no record has yet."""
        for _ in range(PSEUDONYM_ATTEMPTS):
            candidate = (
                PSEUDONYM_PREFIX + secrets.token_hex(PSEUDONYM_BYTES).upper()
            )
            taken = self.connection.execute(
                "SELECT 1 FROM identity WHERE pseudonym = ?", (candidate,)
            ).fetchone()
            if not taken:
                return candidate
        raise IdentityStoreError("no free pseudonym after several draws")

    def add(self, record: IdentityRecord) -> str:
        """Store an identity record and return its new pseudonym."""
        with self.lock:
            pseudonym = self.new_pseudonym()
            self.connection.execute(
                "INSERT INTO identity VALUES (?, ?, ?, ?, ?)",
                (
                    pseudonym,
                    record.name,
                    json.dumps(record.emails),
                    json.dumps(record.phones),
                    json.dumps(record.links),
                ),
            )
            self.connection.commit()
            return pseudonym

    def confirm(
        self,
        pseudonym: str,
        name: str,
        email: str | None,
        phone: str | None,
    ) -> bool:
        """Put a typed identity on a record; nothing is returned of it.

        The name replaces the stored one (a guess may have been a title),
        the e-mail and phone go before the stored ones. False when there is
        no record with this pseudonym.
        """
        with self.lock:
            row = self.connection.execute(
                "SELECT emails, phones FROM identity WHERE pseudonym = ?",
                (pseudonym,),
            ).fetchone()
            if row is None:
                return False
            lists = []
            for stored, given in zip(row, (email, phone), strict=True):
                values = [given] if given else []
                lists.append(
                    json.dumps(
                        list(dict.fromkeys([*values, *json.loads(stored)]))
                    )
                )
            self.connection.execute(
                "UPDATE identity SET name = ?, emails = ?, phones = ? "
                "WHERE pseudonym = ?",
                (name, *lists, pseudonym),
            )
            self.connection.commit()
            return True

    def find(self, record: IdentityRecord) -> str | None:
        """Return the pseudonym of a record that is the same person, or None.

        The same person means every value equal (e-mails compared without
        regard to case) and at least one e-mail address or phone number,
        which belong to one person. A name alone is never enough: two
        people can share a name, and merging them would silently drop a
        candidate. Nothing is opened for the caller, only a pseudonym
        comes back.
        """
        if not (record.emails or record.phones):
            return None
        wanted = comparable(record)
        with self.lock:
            rows = self.connection.execute(
                "SELECT pseudonym, name, emails, phones, links "
                "FROM identity ORDER BY rowid"
            ).fetchall()
        for pseudonym, name, emails, phones, links in rows:
            stored = IdentityRecord(
                name,
                tuple(json.loads(emails)),
                tuple(json.loads(phones)),
                tuple(json.loads(links)),
            )
            if comparable(stored) == wanted:
                return pseudonym
        return None

    def has(self, pseudonym: str) -> bool:
        """Tell whether a record has this pseudonym; opens nothing."""
        with self.lock:
            return (
                self.connection.execute(
                    "SELECT 1 FROM identity WHERE pseudonym = ?",
                    (pseudonym,),
                ).fetchone()
                is not None
            )

    def reveal(self, pseudonym: str, grant: RevealGrant) -> IdentityRecord:
        """Return the identity behind a pseudonym and record the opening.

        Args:
            pseudonym: The pseudonym of the candidate.
            grant: Who approved the opening and why.

        Raises:
            IdentityStoreError: If no record has this pseudonym; nothing
                is written to the audit table then.
        """
        with self.lock:
            row = self.connection.execute(
                "SELECT name, emails, phones, links FROM identity "
                "WHERE pseudonym = ?",
                (pseudonym,),
            ).fetchone()
            if row is None:
                raise IdentityStoreError("no record has this pseudonym")
            self.connection.execute(
                "INSERT INTO audit VALUES (?, ?, ?, ?)",
                (time.time(), pseudonym, grant.approved_by, grant.reason),
            )
            self.connection.commit()
        name, emails, phones, links = row
        return IdentityRecord(
            name=name,
            emails=tuple(json.loads(emails)),
            phones=tuple(json.loads(phones)),
            links=tuple(json.loads(links)),
        )

    def show_names(
        self, invited: list[tuple[str, int]], shown_to: str
    ) -> dict[str, str]:
        """Return the names of invited candidates and record the showing.

        Only the name is read, never an e-mail address, phone or link. The
        caller (the approval service) gives each pseudonym with the number
        of its sent invitation; this module does not check that, the record
        audit does. A row of `shown` is written for each name returned; a
        candidate with no record (erased) or no name gives nothing and
        writes nothing.

        Args:
            invited: Pairs of a pseudonym and its invitation's number.
            shown_to: The role the names are shown to.
        """
        if not shown_to.strip():
            raise ValueError("a showing needs the person it is shown to")
        found: dict[str, str] = {}
        with self.lock:
            now = time.time()
            for pseudonym, request_id in invited:
                row = self.connection.execute(
                    "SELECT name FROM identity WHERE pseudonym = ?",
                    (pseudonym,),
                ).fetchone()
                if row is None or not (row[0] or "").strip():
                    continue
                found[pseudonym] = row[0]
                self.connection.execute(
                    "INSERT INTO shown VALUES (?, ?, ?, ?)",
                    (now, pseudonym, shown_to, request_id),
                )
            self.connection.commit()
        return found

    def showings(self) -> list[tuple[float, str, str, int]]:
        """List every name shown: time, pseudonym, to whom, invitation."""
        with self.lock:
            rows = self.connection.execute(
                "SELECT at, pseudonym, shown_to, request_id FROM shown "
                "ORDER BY rowid"
            ).fetchall()
        return [tuple(row) for row in rows]

    def erase(
        self, pseudonym: str, erased_by: str, what: str, identity: bool = True
    ) -> bool:
        """Write down an erasure and, with `identity`, delete the identity.

        The row of the erasure holds the pseudonym, who asked and what was
        erased ("cv" or "cv and identity"), no identity value. Returns
        whether an identity was there. The record is written even when
        there was none (the CV alone can be erased).
        """
        with self.lock:
            cursor = self.connection.execute(
                "DELETE FROM identity WHERE pseudonym = ? AND ?",
                (pseudonym, int(identity)),
            )
            self.connection.execute(
                "INSERT INTO erasure VALUES (?, ?, ?, ?)",
                (time.time(), pseudonym, erased_by, what),
            )
            self.connection.commit()
            return cursor.rowcount == 1

    def erasures(self) -> list[tuple[float, str, str, str]]:
        """List every erasure: time, pseudonym, who asked and what.

        In the order written, not by time: a wall clock can step back.
        """
        with self.lock:
            rows = self.connection.execute(
                "SELECT at, pseudonym, erased_by, what FROM erasure "
                "ORDER BY rowid"
            ).fetchall()
        return [tuple(row) for row in rows]

    def erased_identities(self) -> frozenset[str]:
        """Return the pseudonyms whose identity was erased.

        An erasure of the CV alone keeps the identity, so its candidate
        can still be told of a change and is not in the set.
        """
        with self.lock:
            rows = self.connection.execute(
                "SELECT DISTINCT pseudonym FROM erasure WHERE what = ?",
                ("cv and identity",),
            ).fetchall()
        return frozenset(row[0] for row in rows)

    def audit_log(self) -> list[tuple[float, str, str, str]]:
        """List every opening: time, pseudonym, approver and reason.

        In the order written, not by time: a wall clock can step back.
        """
        rows = self.connection.execute(
            "SELECT at, pseudonym, approved_by, reason FROM audit "
            "ORDER BY rowid"
        )
        return [tuple(row) for row in rows]

    def count(self) -> int:
        """Count the stored identities."""
        with self.lock:
            return self.connection.execute(
                "SELECT COUNT(*) FROM identity"
            ).fetchone()[0]
