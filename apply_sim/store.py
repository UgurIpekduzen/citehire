"""The small database of the application simulation: one table of its own.

It keeps what the simulated job site needs to show a candidate their code
and to mark an application withdrawn: the code the API gave, the posting, the
pseudonym the API gave the CV, the time and the version of the consent
text. It holds no name, no contact detail and no CV text (the API keeps the
CV and the identity in its own stores), and it is not the database of the
CiteHire application.

What it does not do: judge or rank anything, or know who a pseudonym is.
"""

import sqlite3
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

SCHEMA = (
    "CREATE TABLE IF NOT EXISTS application ("
    "code TEXT PRIMARY KEY, posting_id TEXT NOT NULL, "
    "pseudonym TEXT NOT NULL, received_at TEXT NOT NULL, "
    "consent_version TEXT NOT NULL, withdrawn_at TEXT)"
)


@dataclass(frozen=True)
class Application:
    """One application as the simulation remembers it."""

    code: str
    posting_id: str
    pseudonym: str
    received_at: str
    consent_version: str
    withdrawn_at: str | None


class Store:
    """The applications of the simulation, in a file of its own."""

    def __init__(self, path: Path | str) -> None:
        """Open the file (made when missing) and make the table."""
        if str(path) != ":memory:":
            Path(path).parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(str(path), check_same_thread=False)
        self.db.execute(SCHEMA)
        self.db.commit()

    def close(self) -> None:
        """Close the file."""
        self.db.close()

    def record(
        self,
        posting_id: str,
        pseudonym: str,
        consent_version: str,
        code: str = "",
    ) -> str:
        """Keep an application and return its code.

        The code is the one the API made (it withdraws the person there);
        this site makes none. The same person (the same pseudonym) applying
        to the same posting again keeps the code of the application that is
        still open and only gets a new time; a withdrawn application starts
        a new one. With no code given and no open application nothing is
        kept and "" comes back: the API gives a code once, and there is
        nothing to hand out.
        """
        now = datetime.now(UTC).isoformat(timespec="seconds")
        found = self.db.execute(
            "SELECT code FROM application WHERE posting_id = ? AND "
            "pseudonym = ? AND withdrawn_at IS NULL",
            (posting_id, pseudonym),
        ).fetchone()
        if found:
            self.db.execute(
                "UPDATE application SET received_at = ?, "
                "consent_version = ? WHERE code = ?",
                (now, consent_version, found[0]),
            )
            self.db.commit()
            return found[0]
        if not code:
            return ""
        self.db.execute(
            "INSERT INTO application VALUES (?, ?, ?, ?, ?, NULL)",
            (code, posting_id, pseudonym, now, consent_version),
        )
        self.db.commit()
        return code

    def find(self, code: str) -> Application | None:
        """Return the open application of a code, or None."""
        row = self.db.execute(
            "SELECT code, posting_id, pseudonym, received_at, "
            "consent_version, withdrawn_at FROM application "
            "WHERE code = ? AND withdrawn_at IS NULL",
            (code,),
        ).fetchone()
        return Application(*row) if row else None

    def withdraw_person(self, pseudonym: str) -> int:
        """Mark every open application of a pseudonym withdrawn.

        The API erases the person, not one application, so all of them go.
        Returns how many were open.
        """
        now = datetime.now(UTC).isoformat(timespec="seconds")
        cursor = self.db.execute(
            "UPDATE application SET withdrawn_at = ? "
            "WHERE pseudonym = ? AND withdrawn_at IS NULL",
            (now, pseudonym),
        )
        self.db.commit()
        return cursor.rowcount

    def count(self) -> int:
        """Return how many applications are open."""
        return self.db.execute(
            "SELECT COUNT(*) FROM application WHERE withdrawn_at IS NULL"
        ).fetchone()[0]
