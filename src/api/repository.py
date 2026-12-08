"""Where the API keeps what it has seen: postings, CV content, judgements.

On disk, in an encrypted SQLCipher file of its own (the same passphrase as
the identity store, a different file), so a restart loses nothing and the
judgements already paid for in model time are not asked again. Without a
path it keeps everything in memory, for tests.

What is kept is pseudonymous: posting texts, the identity-free content of
CVs under their pseudonym, how each CV came in (a recruiter added it, or the
person applied to a posting) and the model's judgements with their quotes.
Identity is not here; it lives in the identity store behind `src/identity`.
The team list is here too: the people of the hiring team who ask, decide
and erase, each a short label (a first name) and a role. It holds no value
of a candidate.
The file is encrypted anyway, because content without a name can still
point to a person when read together with other things.

Judgements are keyed by posting and a hash of the CV content, so equal
content is judged once and a CV that changed is judged again. Each also
carries the stamp of the judge that made it (`judgement_stamp`): one made by
another model build or an older version of the rules is not used, and is
deleted when the file is opened.
"""

import hashlib
import json
import secrets
import threading
import uuid
from dataclasses import asdict, astuple, dataclass
from datetime import UTC, datetime
from pathlib import Path

import sqlcipher3

from src import private_file
from src.api import reading_signals
from src.knowledge import (
    job_posting,
    judgement_stamp,
    ranking,
    requirement_match,
)
from src.knowledge.job_posting import Requirement

SCHEMA = (
    "CREATE TABLE IF NOT EXISTS posting ("
    "id TEXT PRIMARY KEY, text TEXT, extraction TEXT, "
    "approved INTEGER NOT NULL DEFAULT 0)",
    # How each uploaded posting was read and what a person corrected, in
    # numbers only (`reading_signals`): no text, name or quote.
    "CREATE TABLE IF NOT EXISTS reading_signal ("
    "posting_id TEXT PRIMARY KEY, read_by TEXT NOT NULL, "
    "skipped TEXT NOT NULL DEFAULT '', reviewed INTEGER NOT NULL DEFAULT 0, "
    + ", ".join(
        f"{column} INTEGER NOT NULL DEFAULT 0"
        for column in (*reading_signals.READING, *reading_signals.REVIEW)
    )
    + ")",
    "CREATE TABLE IF NOT EXISTS cv (pseudonym TEXT PRIMARY KEY, content TEXT)",
    # How far the separation of a CV can be trusted. A CV with no row (kept
    # before this table) counts as usable.
    "CREATE TABLE IF NOT EXISTS cv_identity ("
    "pseudonym TEXT PRIMARY KEY, status TEXT NOT NULL)",
    # The CVs whose file the OCR model read only in part, as far as the
    # second look could tell. A CV with no row was read whole or came as
    # text.
    "CREATE TABLE IF NOT EXISTS cv_partly_read (pseudonym TEXT PRIMARY KEY)",
    # The CVs whose reading still holds a range of dates apart from every
    # job (`date_places.left_apart`): a job's years may be unknown.
    "CREATE TABLE IF NOT EXISTS cv_dates_apart (pseudonym TEXT PRIMARY KEY)",
    # A newer CV an application brought for a person already in the pool:
    # it waits here, read by no ranking, card or model, until a person
    # takes it in place of the kept one or turns it down. One a person: a
    # later one replaces it. Its identity was cut like every CV's.
    "CREATE TABLE IF NOT EXISTS cv_pending ("
    "pseudonym TEXT PRIMARY KEY, content TEXT NOT NULL, "
    "posting_id TEXT NOT NULL, received_at TEXT NOT NULL, "
    "identity TEXT NOT NULL, partly_read INTEGER NOT NULL, "
    "dates_apart INTEGER NOT NULL)",
    "CREATE TABLE IF NOT EXISTS judgement ("
    "posting_id TEXT, content_hash TEXT, result TEXT, stamp TEXT, "
    "PRIMARY KEY (posting_id, content_hash))",
    # Where a CV came from: one row for each way a person came in. The same
    # person may be added by a recruiter and may apply to two postings, so
    # this is not a column of the cv table. An empty posting_id means the
    # CV is not tied to a posting.
    #
    # An application also keeps the version of the consent text the person
    # agreed to and a code that lets the person withdraw without a token:
    # the code is the credential, so it is never listed. `whole` says what
    # the code takes away: 1 the person (the application brought them into
    # the pool), 0 this application only (it matched a person already
    # there, and a name and an address prove nothing about the sender).
    "CREATE TABLE IF NOT EXISTS cv_origin ("
    "pseudonym TEXT NOT NULL, source TEXT NOT NULL, "
    "posting_id TEXT NOT NULL DEFAULT '', added_at TEXT NOT NULL, "
    "consent TEXT NOT NULL DEFAULT '', "
    "withdraw_code TEXT NOT NULL DEFAULT '', "
    "whole INTEGER NOT NULL DEFAULT 1, "
    "PRIMARY KEY (pseudonym, source, posting_id))",
    # What a person answered about a requirement of years that waited for a
    # check. Rows are added, never changed: the newest for a requirement
    # counts, and a row whose requirements were replaced is void. It holds
    # for the judged text and the judge it was given under.
    "CREATE TABLE IF NOT EXISTS years_check ("
    "posting_id TEXT NOT NULL, pseudonym TEXT NOT NULL, "
    "content_hash TEXT NOT NULL, skill TEXT NOT NULL, "
    "choice TEXT NOT NULL, decided_by TEXT NOT NULL, "
    "decided_at TEXT NOT NULL, stamp TEXT NOT NULL, "
    "void INTEGER NOT NULL DEFAULT 0)",
    # The hiring team: the only names a decision, an answer about years or
    # an erasure may carry (see app.py). `key` is the name folded, so
    # "Ayse" and "ayse" are one person. A person taken off the list is
    # deleted; the records that name them keep the name as written.
    "CREATE TABLE IF NOT EXISTS team ("
    "id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL, "
    "role TEXT NOT NULL, key TEXT NOT NULL UNIQUE, added_at TEXT NOT NULL)",
    # Candidates a person set aside for a posting: no invitation now, kept
    # for later. One row a candidate and posting; taking one out deletes
    # it. It changes no score or rank and sends nothing, so it does not go
    # through the approval queue; it holds a pseudonym, a team label and a
    # note that passed the identity scan, no identity value.
    "CREATE TABLE IF NOT EXISTS reserve ("
    "posting_id TEXT NOT NULL, pseudonym TEXT NOT NULL, "
    "reserved_by TEXT NOT NULL, reserved_at TEXT NOT NULL, "
    "note TEXT NOT NULL DEFAULT '', PRIMARY KEY (posting_id, pseudonym))",
)


@dataclass(frozen=True)
class Reserve:
    """Who set a candidate aside for a posting, when, and why."""

    reserved_by: str
    reserved_at: str
    note: str


# The two ways a CV comes in. A recruiter adds a CV they hold; an
# application is a candidate sending their own CV for one posting.
SOURCE_RECRUITER = "recruiter"
SOURCE_APPLICATION = "application"
SOURCES = (SOURCE_RECRUITER, SOURCE_APPLICATION)
# 9 random bytes make a 12-character code: 72 bits, not guessable by asking
# the withdrawal endpoint, which has no other credential.
WITHDRAW_CODE_BYTES = 9


@dataclass(frozen=True)
class PendingCv:
    """A newer CV of a person already in the pool, waiting for a person."""

    pseudonym: str
    # Identity-free, cut like every CV's.
    content: str
    # The posting whose application brought it.
    posting_id: str
    received_at: str
    # What the separation of this text found, and what its reading marked:
    # they become the CV's when the text is taken.
    identity: str
    partly_read: bool
    dates_apart: bool


@dataclass(frozen=True)
class Withdrawal:
    """What a withdrawal code takes away."""

    pseudonym: str
    posting_id: str
    # True: the person (the code of the application that brought them in);
    # False: this one application only.
    whole: bool


class RepositoryError(Exception):
    """The repository file could not be opened."""


class TeamError(Exception):
    """A change to the team list that cannot be made."""


@dataclass(frozen=True)
class Member:
    """A person of the hiring team."""

    id: int
    name: str
    role: str


def team_key(name: str) -> str:
    """Return the form of a name two spellings of one person share."""
    return " ".join(name.split()).casefold()


@dataclass(frozen=True)
class Origin:
    """One way a CV came into the pool."""

    source: str
    posting_id: str
    added_at: str
    # The version of the consent text an applicant agreed to ("" for a
    # recruiter's CV). The code to withdraw is not part of this: it is a
    # credential and is given once, when the note is made.
    consent: str = ""


@dataclass
class StoredPosting:
    """A posting and what was extracted from it."""

    text: str
    extraction: job_posting.Extraction
    # True once a person has confirmed or corrected the requirements.
    approved: bool = False


def quote_key(key: str) -> str:
    """Quote a passphrase for the PRAGMA key statement."""
    return "'" + key.replace("'", "''") + "'"


def extraction_to_json(extraction: job_posting.Extraction) -> str:
    """Write an extraction as JSON text."""
    data = {
        "title": extraction.title,
        "requirements": [r.model_dump() for r in extraction.requirements],
        "excluded": [
            {
                "requirement": e.requirement.model_dump(),
                "categories": list(e.categories),
            }
            for e in extraction.excluded
        ],
        "dropped": [asdict(d) for d in extraction.dropped],
        "prompt_tokens": extraction.prompt_tokens,
        "output_tokens": extraction.output_tokens,
        "seconds": extraction.seconds,
    }
    return json.dumps(data, ensure_ascii=False)


def extraction_from_json(text: str) -> job_posting.Extraction:
    """Read an extraction back from JSON text."""
    data = json.loads(text)
    return job_posting.Extraction(
        title=data["title"],
        requirements=tuple(Requirement(**r) for r in data["requirements"]),
        excluded=tuple(
            job_posting.Excluded(
                Requirement(**e["requirement"]), tuple(e["categories"])
            )
            for e in data["excluded"]
        ),
        dropped=tuple(job_posting.Dropped(**d) for d in data["dropped"]),
        prompt_tokens=data["prompt_tokens"],
        output_tokens=data["output_tokens"],
        seconds=data["seconds"],
    )


def result_to_json(result: requirement_match.CvResult) -> str:
    """Write a CV's judgements as JSON text."""
    return json.dumps(asdict(result), ensure_ascii=False)


def result_from_json(text: str) -> requirement_match.CvResult:
    """Read a CV's judgements back from JSON text."""
    data = json.loads(text)
    return requirement_match.CvResult(
        judgements=tuple(
            requirement_match.Judgement(**j) for j in data["judgements"]
        ),
        calls=data["calls"],
        prompt_tokens=data["prompt_tokens"],
        output_tokens=data["output_tokens"],
        seconds=data["seconds"],
    )


def hash_of(content: str) -> str:
    """Return the key under which a CV's judgements are kept."""
    return hashlib.sha256(content.encode("utf-8")).hexdigest()


class Repository:
    """The state of one API instance, on disk or in memory."""

    def __init__(
        self,
        path: Path | None = None,
        key: str | None = None,
        stamp: str | None = None,
    ) -> None:
        """Open the file (creating it) or, with no path, keep memory only.

        Args:
            path: The file, or None to keep memory only.
            key: The passphrase of the file.
            stamp: The stamp of the judge that fills this repository; the
                one of this code and configuration when not given.

        Raises:
            RepositoryError: If the passphrase does not open the file.
        """
        self.lock = threading.RLock()
        self.stamp = stamp or judgement_stamp.stamp()
        encrypted = path is not None and key is not None
        if path is not None:
            path.parent.mkdir(parents=True, exist_ok=True)
            private_file.prepare(path)
        self.connection = sqlcipher3.connect(
            str(path) if path else ":memory:", check_same_thread=False
        )
        if encrypted:
            self.connection.execute(f"PRAGMA key = {quote_key(key)}")
        try:
            for statement in SCHEMA:
                self.connection.execute(statement)
            self.add_missing_columns()
            self.drop_stale_judgements()
            self.drop_orphan_judgements()
            self.connection.commit()
        # A wrong passphrase fails the first page check; sqlcipher3 raises
        # MemoryError for it as well (see src/identity/store.py).
        except (sqlcipher3.DatabaseError, MemoryError) as error:
            self.connection.close()
            raise RepositoryError(
                "the repository did not open: wrong passphrase or not a "
                "repository file"
            ) from error

    def add_missing_columns(self) -> None:
        """Bring a file made by an earlier version up to the schema.

        The first version of the posting table had no "approved" column;
        a repository file from then gets it, with every posting
        not yet approved.
        """
        columns = {
            row[1]
            for row in self.connection.execute("PRAGMA table_info(posting)")
        }
        if "approved" not in columns:
            self.connection.execute(
                "ALTER TABLE posting ADD COLUMN approved "
                "INTEGER NOT NULL DEFAULT 0"
            )
        kept = {
            row[1]
            for row in self.connection.execute("PRAGMA table_info(judgement)")
        }
        if "stamp" not in kept:
            self.connection.execute(
                "ALTER TABLE judgement ADD COLUMN stamp TEXT"
            )
        notes = {
            row[1]
            for row in self.connection.execute("PRAGMA table_info(cv_origin)")
        }
        for column in ("consent", "withdraw_code"):
            if column not in notes:
                self.connection.execute(
                    f"ALTER TABLE cv_origin ADD COLUMN {column} "
                    "TEXT NOT NULL DEFAULT ''"
                )
        if "whole" not in notes:
            self.connection.execute(
                "ALTER TABLE cv_origin ADD COLUMN whole "
                "INTEGER NOT NULL DEFAULT 1"
            )
            # A file from before the column: only a person's first note can
            # have brought them in, so every later one reaches itself only.
            # A CV kept from before the notes has none, and its first
            # application keeps the whole code: not knowable now.
            self.connection.execute(
                "UPDATE cv_origin SET whole = 0 WHERE rowid > "
                "(SELECT MIN(rowid) FROM cv_origin AS first "
                "WHERE first.pseudonym = cv_origin.pseudonym)"
            )

    def drop_stale_judgements(self) -> None:
        """Delete the judgements another judge made.

        A row with no stamp (a file from before stamps) or with a stamp
        other than this judge's is out of date; the CV is judged again the
        next time it is asked for.
        """
        self.connection.execute(
            "DELETE FROM judgement WHERE stamp IS NOT ?", (self.stamp,)
        )

    def held_texts(self) -> set[tuple[str, str]]:
        """Each posting with the hash of every text a CV is judged by for it.

        A judgement belongs to the text the ranking judged
        (`ranking.judged_text`), which is not always the whole CV.
        """
        with self.lock:
            postings = self.connection.execute(
                "SELECT id, text FROM posting"
            ).fetchall()
            contents = [
                row[0]
                for row in self.connection.execute("SELECT content FROM cv")
            ]
        return {
            (posting_id, hash_of(ranking.judged_text(text, content)))
            for posting_id, text in postings
            for content in contents
        }

    def drop_orphan_judgements(self) -> None:
        """Delete the judgements no CV of the pool is judged by any more.

        A judgement holds quotes of a CV, so it must not outlive the text:
        a deleted CV, a content changed by an identity confirmation, a CV
        added again. Until 2026-11-30 deletion looked for the hash of the
        whole CV and missed one with a sentence copied from the posting; the
        rows left then go when the file is opened.
        """
        with self.lock:
            held = self.held_texts()
            kept = self.connection.execute(
                "SELECT posting_id, content_hash FROM judgement"
            ).fetchall()
            self.connection.executemany(
                "DELETE FROM judgement WHERE posting_id = ? "
                "AND content_hash = ?",
                [row for row in kept if tuple(row) not in held],
            )

    def save_if_held(
        self,
        posting_id: str,
        content: str,
        result: requirement_match.CvResult,
        requirements: list[Requirement],
    ) -> None:
        """Keep a judgement unless it went out of date while it was made.

        It is left out when its CV went, or when the posting got another
        list of requirements than the one it was made against.
        """
        with self.lock:
            if (posting_id, hash_of(content)) not in self.held_texts():
                return
            if self.asks_for(posting_id, requirements):
                self.save_judgement(posting_id, content, result)

    def asks_for(
        self, posting_id: str, requirements: list[Requirement]
    ) -> bool:
        """Say whether this is still the posting's list of requirements."""
        stored = self.get_posting(posting_id)
        return stored is not None and list(
            stored.extraction.requirements
        ) == list(requirements)

    def close(self) -> None:
        """Close the file."""
        self.connection.close()

    def add_posting(
        self, text: str, extraction: job_posting.Extraction
    ) -> str:
        """Keep a posting and return its new id."""
        posting_id = "P-" + uuid.uuid4().hex[:8].upper()
        with self.lock:
            self.connection.execute(
                "INSERT INTO posting (id, text, extraction) VALUES (?, ?, ?)",
                (posting_id, text, extraction_to_json(extraction)),
            )
            self.connection.commit()
        return posting_id

    def note_reading(
        self,
        posting_id: str,
        read_by: str,
        skipped: str | None,
        counts: dict[str, int],
    ) -> None:
        """Keep the counts of how a posting was read."""
        values = [counts[key] for key in reading_signals.READING]
        columns = ", ".join(reading_signals.READING)
        marks = ", ".join("?" * (3 + len(values)))
        with self.lock:
            self.connection.execute(
                f"INSERT INTO reading_signal (posting_id, read_by, skipped, "
                f"{columns}) VALUES ({marks})",
                (posting_id, read_by, skipped or "", *values),
            )
            self.connection.commit()

    def note_review(self, posting_id: str, counts: dict[str, int]) -> None:
        """Keep what a person changed; a posting is reviewed once.

        A posting uploaded before the counts were kept has no row and gets
        none: nothing says who read it.
        """
        columns = ", ".join(f"{key} = ?" for key in reading_signals.REVIEW)
        values = [counts[key] for key in reading_signals.REVIEW]
        with self.lock:
            self.connection.execute(
                f"UPDATE reading_signal SET reviewed = 1, {columns} "
                "WHERE posting_id = ? AND reviewed = 0",
                (*values, posting_id),
            )
            self.connection.commit()

    def reading_signals(self, limit: int) -> list[dict]:
        """Return the counts of the latest postings, the newest first."""
        columns = (
            "read_by",
            "skipped",
            "reviewed",
            *reading_signals.READING,
            *reading_signals.REVIEW,
        )
        with self.lock:
            rows = self.connection.execute(
                f"SELECT {', '.join(columns)} FROM reading_signal "
                "ORDER BY rowid DESC LIMIT ?",
                (limit,),
            ).fetchall()
        return [dict(zip(columns, row, strict=True)) for row in rows]

    def get_posting(self, posting_id: str) -> StoredPosting | None:
        """Return a posting with its extraction, or None."""
        with self.lock:
            row = self.connection.execute(
                "SELECT text, extraction, approved FROM posting WHERE id = ?",
                (posting_id,),
            ).fetchone()
        if row is None:
            return None
        return StoredPosting(
            row[0], extraction_from_json(row[1]), bool(row[2])
        )

    def replace_requirements(
        self, posting_id: str, requirements: list[Requirement]
    ) -> StoredPosting | None:
        """Keep the requirements a person confirmed or corrected.

        The list replaces the extracted one; what was excluded as protected
        and what the checks dropped stay as they were. The judgements kept
        for the posting are deleted, because each one is made against a
        list of requirements and the list changed.

        Returns:
            The posting as kept, or None if there is no such posting.
        """
        stored = self.get_posting(posting_id)
        if stored is None:
            return None
        old = stored.extraction
        extraction = job_posting.Extraction(
            old.title,
            tuple(requirements),
            old.excluded,
            old.dropped,
            old.prompt_tokens,
            old.output_tokens,
            old.seconds,
        )
        with self.lock:
            self.connection.execute(
                "UPDATE posting SET extraction = ?, approved = 1 WHERE id = ?",
                (extraction_to_json(extraction), posting_id),
            )
            self.connection.execute(
                "DELETE FROM judgement WHERE posting_id = ?", (posting_id,)
            )
            self.connection.execute(
                "UPDATE years_check SET void = 1 WHERE posting_id = ?",
                (posting_id,),
            )
            self.connection.commit()
        return StoredPosting(stored.text, extraction, True)

    def posting_ids(self) -> list[str]:
        """List the posting ids in the order they were added."""
        with self.lock:
            rows = self.connection.execute(
                "SELECT id FROM posting ORDER BY rowid"
            ).fetchall()
        return [row[0] for row in rows]

    def add_cv(self, pseudonym: str, content: str) -> None:
        """Keep the identity-free content of a CV under its pseudonym."""
        with self.lock:
            again = self.get_cv(pseudonym) is not None
            self.connection.execute(
                "INSERT OR REPLACE INTO cv VALUES (?, ?)",
                (pseudonym, content),
            )
            if again:
                self.drop_orphan_judgements()
            self.connection.commit()

    def get_cv(self, pseudonym: str) -> str | None:
        """Return the content of a CV, or None."""
        with self.lock:
            row = self.connection.execute(
                "SELECT content FROM cv WHERE pseudonym = ?", (pseudonym,)
            ).fetchone()
        return row[0] if row else None

    def delete_cv(self, pseudonym: str) -> bool:
        """Delete a CV and the judgements only it was judged by.

        A judgement another CV of the same judged text still needs stays.
        Returns whether a CV was there.
        """
        with self.lock:
            row = self.connection.execute(
                "SELECT content FROM cv WHERE pseudonym = ?", (pseudonym,)
            ).fetchone()
            if row is None:
                return False
            self.connection.execute(
                "DELETE FROM cv WHERE pseudonym = ?", (pseudonym,)
            )
            self.drop_orphan_judgements()
            self.connection.execute(
                "DELETE FROM cv_origin WHERE pseudonym = ?", (pseudonym,)
            )
            self.connection.execute(
                "DELETE FROM cv_identity WHERE pseudonym = ?", (pseudonym,)
            )
            self.connection.execute(
                "DELETE FROM cv_partly_read WHERE pseudonym = ?", (pseudonym,)
            )
            self.connection.execute(
                "DELETE FROM cv_dates_apart WHERE pseudonym = ?", (pseudonym,)
            )
            self.connection.execute(
                "DELETE FROM years_check WHERE pseudonym = ?", (pseudonym,)
            )
            self.connection.execute(
                "DELETE FROM cv_pending WHERE pseudonym = ?", (pseudonym,)
            )
            self.connection.execute(
                "DELETE FROM reserve WHERE pseudonym = ?", (pseudonym,)
            )
            self.connection.commit()
            return True

    def add_origin(
        self,
        pseudonym: str,
        source: str,
        posting_id: str = "",
        consent: str = "",
        whole: bool = True,
    ) -> str:
        """Note how a CV came in; the same way twice is kept once.

        For an application the version of the consent text is kept (the
        latest one agreed to) and, when the note is new, a code to withdraw
        is made.

        Args:
            pseudonym: the person the CV belongs to.
            source: how it came in, one of `SOURCES`.
            posting_id: the posting applied to ("" for a recruiter's CV).
            consent: the version of the consent text agreed to.
            whole: whether the code erases the person. Give False when the
                application matched a person already in the pool: its
                sender only showed a name and an address, so its code takes
                back this application and nothing else.

        Returns:
            The code to withdraw, only when an application note was just
            made; "" otherwise (a second application for the same posting,
            or a recruiter's CV). A code is not given twice: whoever sends
            the same CV again must not be handed the means to erase the
            person.
        """
        if source not in SOURCES:
            raise ValueError(f"unknown source: {source}")
        now = datetime.now(UTC).isoformat(timespec="seconds")
        code = (
            secrets.token_urlsafe(WITHDRAW_CODE_BYTES)
            if (source == SOURCE_APPLICATION)
            else ""
        )
        with self.lock:
            made = self.connection.execute(
                "INSERT OR IGNORE INTO cv_origin "
                "(pseudonym, source, posting_id, added_at, consent, "
                "withdraw_code, whole) VALUES (?, ?, ?, ?, ?, ?, ?)",
                (pseudonym, source, posting_id, now, consent, code, whole),
            ).rowcount
            if not made and source == SOURCE_APPLICATION:
                self.connection.execute(
                    "UPDATE cv_origin SET consent = ? WHERE pseudonym = ? "
                    "AND source = ? AND posting_id = ?",
                    (consent, pseudonym, source, posting_id),
                )
            self.connection.commit()
        return code if made else ""

    def withdrawal_of(self, code: str) -> Withdrawal | None:
        """Return what a withdrawal code takes away, or None."""
        if not code:
            return None
        with self.lock:
            row = self.connection.execute(
                "SELECT pseudonym, posting_id, whole FROM cv_origin "
                "WHERE source = ? AND withdraw_code = ?",
                (SOURCE_APPLICATION, code),
            ).fetchone()
        return Withdrawal(row[0], row[1], bool(row[2])) if row else None

    def drop_application(self, pseudonym: str, posting_id: str) -> bool:
        """Remove one application note; True when there was one."""
        with self.lock:
            gone = self.connection.execute(
                "DELETE FROM cv_origin WHERE pseudonym = ? AND source = ? "
                "AND posting_id = ?",
                (pseudonym, SOURCE_APPLICATION, posting_id),
            ).rowcount
            self.connection.commit()
        return bool(gone)

    def origins(self) -> dict[str, list[Origin]]:
        """Return the ways each CV came in, in the order they happened."""
        with self.lock:
            rows = self.connection.execute(
                "SELECT pseudonym, source, posting_id, added_at, consent "
                "FROM cv_origin ORDER BY rowid"
            ).fetchall()
        found: dict[str, list[Origin]] = {}
        for pseudonym, source, posting_id, added_at, consent in rows:
            found.setdefault(pseudonym, []).append(
                Origin(source, posting_id, added_at, consent)
            )
        return found

    def applicants(self, posting_id: str) -> set[str]:
        """Return the pseudonyms of the people who applied to a posting."""
        with self.lock:
            rows = self.connection.execute(
                "SELECT pseudonym FROM cv_origin "
                "WHERE source = ? AND posting_id = ?",
                (SOURCE_APPLICATION, posting_id),
            ).fetchall()
        return {row[0] for row in rows}

    def set_identity_status(self, pseudonym: str, status: str) -> None:
        """Keep how far the separation of a CV can be trusted."""
        with self.lock:
            self.connection.execute(
                "INSERT OR REPLACE INTO cv_identity VALUES (?, ?)",
                (pseudonym, status),
            )
            self.connection.commit()

    def identity_statuses(self) -> dict[str, str]:
        """Return the kept statuses, pseudonym to status."""
        with self.lock:
            rows = self.connection.execute(
                "SELECT pseudonym, status FROM cv_identity"
            ).fetchall()
        return dict(rows)

    def set_partly_read(self, pseudonym: str, partly: bool) -> None:
        """Mark or clear that the last reading of a CV left a part out."""
        statement = (
            "INSERT OR IGNORE INTO cv_partly_read VALUES (?)"
            if partly
            else "DELETE FROM cv_partly_read WHERE pseudonym = ?"
        )
        with self.lock:
            self.connection.execute(statement, (pseudonym,))
            self.connection.commit()

    def partly_read(self) -> set[str]:
        """Return the pseudonyms of the CVs read only in part."""
        with self.lock:
            rows = self.connection.execute(
                "SELECT pseudonym FROM cv_partly_read"
            ).fetchall()
        return {row[0] for row in rows}

    def set_dates_apart(self, pseudonym: str, apart: bool) -> None:
        """Mark or clear that the last reading left dates apart from jobs."""
        statement = (
            "INSERT OR IGNORE INTO cv_dates_apart VALUES (?)"
            if apart
            else "DELETE FROM cv_dates_apart WHERE pseudonym = ?"
        )
        with self.lock:
            self.connection.execute(statement, (pseudonym,))
            self.connection.commit()

    def dates_apart(self) -> set[str]:
        """Return the pseudonyms of the CVs with dates apart from jobs."""
        with self.lock:
            rows = self.connection.execute(
                "SELECT pseudonym FROM cv_dates_apart"
            ).fetchall()
        return {row[0] for row in rows}

    def set_pending(self, pending: PendingCv) -> None:
        """Keep a newer CV for a person to decide on; a later one wins."""
        with self.lock:
            self.connection.execute(
                "INSERT OR REPLACE INTO cv_pending VALUES "
                "(?, ?, ?, ?, ?, ?, ?)",
                (
                    pending.pseudonym,
                    pending.content,
                    pending.posting_id,
                    pending.received_at,
                    pending.identity,
                    pending.partly_read,
                    pending.dates_apart,
                ),
            )
            self.connection.commit()

    def get_pending(self, pseudonym: str) -> PendingCv | None:
        """Return the newer CV that waits for a person, or None."""
        with self.lock:
            row = self.connection.execute(
                "SELECT pseudonym, content, posting_id, received_at, "
                "identity, partly_read, dates_apart FROM cv_pending "
                "WHERE pseudonym = ?",
                (pseudonym,),
            ).fetchone()
        if row is None:
            return None
        return PendingCv(*row[:5], bool(row[5]), bool(row[6]))

    def pending(self) -> set[str]:
        """Return the pseudonyms with a newer CV waiting for a person."""
        with self.lock:
            rows = self.connection.execute(
                "SELECT pseudonym FROM cv_pending"
            ).fetchall()
        return {row[0] for row in rows}

    def drop_pending(self, pseudonym: str) -> bool:
        """Forget the newer CV of a person; True when there was one."""
        with self.lock:
            gone = self.connection.execute(
                "DELETE FROM cv_pending WHERE pseudonym = ?", (pseudonym,)
            ).rowcount
            self.connection.commit()
        return bool(gone)

    def team(self) -> list[Member]:
        """Return the hiring team in the order the people were added."""
        with self.lock:
            rows = self.connection.execute(
                "SELECT id, name, role FROM team ORDER BY id"
            ).fetchall()
        return [Member(*row) for row in rows]

    def member_named(self, name: str) -> Member | None:
        """Return the person of the team with this name, any case, or None."""
        with self.lock:
            row = self.connection.execute(
                "SELECT id, name, role FROM team WHERE key = ?",
                (team_key(name),),
            ).fetchone()
        return None if row is None else Member(*row)

    def add_member(self, name: str, role: str) -> Member:
        """Add a person to the team.

        Raises:
            TeamError: If the team has a person of this name.
        """
        with self.lock:
            if self.member_named(name) is not None:
                raise TeamError("the team has a person of this name")
            cursor = self.connection.execute(
                "INSERT INTO team (name, role, key, added_at) "
                "VALUES (?, ?, ?, ?)",
                (name, role, team_key(name), datetime.now(UTC).isoformat()),
            )
            self.connection.commit()
            return Member(cursor.lastrowid, name, role)

    def change_member(self, member_id: int, name: str, role: str) -> Member:
        """Change the name or role of a person; the records keep the old.

        Raises:
            TeamError: If there is no such person or another has the name.
        """
        with self.lock:
            other = self.member_named(name)
            if other is not None and other.id != member_id:
                raise TeamError("the team has a person of this name")
            changed = self.connection.execute(
                "UPDATE team SET name = ?, role = ?, key = ? WHERE id = ?",
                (name, role, team_key(name), member_id),
            ).rowcount
            self.connection.commit()
        if not changed:
            raise TeamError("no such person on the team")
        return Member(member_id, name, role)

    def remove_member(self, member_id: int) -> bool:
        """Take a person off the team; True when there was one."""
        with self.lock:
            gone = self.connection.execute(
                "DELETE FROM team WHERE id = ?", (member_id,)
            ).rowcount
            self.connection.commit()
        return bool(gone)

    def replace_content(self, pseudonym: str, content: str) -> None:
        """Change the content of a CV in place, keeping its place."""
        with self.lock:
            self.connection.execute(
                "UPDATE cv SET content = ? WHERE pseudonym = ?",
                (content, pseudonym),
            )
            self.drop_orphan_judgements()
            self.connection.commit()

    def cvs(self) -> dict[str, str]:
        """Return the CVs a model may read, in the order added.

        A CV whose identity is uncertain is left out: its text may still
        hold the name. Whatever ranks, judges or answers reads this; the
        pool's list and its ceiling read `all_cvs`.
        """
        unsure = {
            pseudonym
            for pseudonym, status in self.identity_statuses().items()
            if status == "uncertain"
        }
        return {
            pseudonym: content
            for pseudonym, content in self.all_cvs().items()
            if pseudonym not in unsure
        }

    def all_cvs(self) -> dict[str, str]:
        """Return every CV, pseudonym to content, in the order added."""
        with self.lock:
            rows = self.connection.execute(
                "SELECT pseudonym, content FROM cv ORDER BY rowid"
            ).fetchall()
        return {row[0]: row[1] for row in rows}

    def get_judgement(
        self, posting_id: str, content: str
    ) -> requirement_match.CvResult | None:
        """Return the kept judgements of a CV for a posting, or None."""
        with self.lock:
            row = self.connection.execute(
                "SELECT result FROM judgement WHERE posting_id = ? AND "
                "content_hash = ? AND stamp = ?",
                (posting_id, hash_of(content), self.stamp),
            ).fetchone()
        return result_from_json(row[0]) if row else None

    def kept_judgements(
        self, posting_id: str
    ) -> dict[str, requirement_match.CvResult]:
        """Return the kept judgements of a posting, by hash of the CV.

        Reads the kept rows only, so it can run while another request is
        judging the pool: it shows how far that request has come.
        """
        with self.lock:
            rows = self.connection.execute(
                "SELECT content_hash, result FROM judgement "
                "WHERE posting_id = ? AND stamp = ?",
                (posting_id, self.stamp),
            ).fetchall()
        return {row[0]: result_from_json(row[1]) for row in rows}

    def save_judgement(
        self,
        posting_id: str,
        content: str,
        result: requirement_match.CvResult,
    ) -> None:
        """Keep the judgements of a CV for a posting."""
        with self.lock:
            self.connection.execute(
                "INSERT OR REPLACE INTO judgement VALUES (?, ?, ?, ?)",
                (
                    posting_id,
                    hash_of(content),
                    result_to_json(result),
                    self.stamp,
                ),
            )
            self.connection.commit()

    def add_check(
        self,
        posting_id: str,
        pseudonym: str,
        content: str,
        skill: str,
        choice: str,
        decided_by: str,
    ) -> None:
        """Keep a person's answer about a requirement of years.

        Args:
            posting_id: The posting the judgement is for.
            pseudonym: The candidate.
            content: The judged text (`ranking.judged_text`).
            skill: The requirement's name.
            choice: One of `years_check.CHOICES`.
            decided_by: The person's label, already checked by the caller.
        """
        with self.lock:
            self.connection.execute(
                "INSERT INTO years_check (posting_id, pseudonym, "
                "content_hash, skill, choice, decided_by, decided_at, stamp) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    posting_id,
                    pseudonym,
                    hash_of(content),
                    skill,
                    choice,
                    decided_by,
                    datetime.now(UTC).isoformat(),
                    self.stamp,
                ),
            )
            self.connection.commit()

    def checks(
        self, posting_id: str, pseudonym: str, content: str
    ) -> dict[str, str]:
        """The newest valid answer for each requirement of one candidate."""
        with self.lock:
            rows = self.connection.execute(
                "SELECT skill, choice FROM years_check WHERE posting_id = ? "
                "AND pseudonym = ? AND content_hash = ? AND stamp = ? "
                "AND void = 0 ORDER BY rowid",
                (posting_id, pseudonym, hash_of(content), self.stamp),
            ).fetchall()
        return dict(rows)

    def check_history(
        self, posting_id: str, pseudonym: str, content: str
    ) -> list[tuple[str, str, str, str]]:
        """Every valid answer about one candidate, oldest first.

        Returns:
            The requirement, the choice, who answered and when.
        """
        with self.lock:
            return self.connection.execute(
                "SELECT skill, choice, decided_by, decided_at "
                "FROM years_check WHERE posting_id = ? AND pseudonym = ? "
                "AND content_hash = ? AND stamp = ? AND void = 0 "
                "ORDER BY rowid",
                (posting_id, pseudonym, hash_of(content), self.stamp),
            ).fetchall()

    def add_reserve(
        self, posting_id: str, pseudonym: str, reserved_by: str, note: str
    ) -> Reserve:
        """Set a candidate aside for a posting; a second call replaces it.

        Args:
            posting_id: The posting.
            pseudonym: The candidate.
            reserved_by: The person's label, already checked by the caller.
            note: Free text that already passed `clean_text`, or "".
        """
        kept = Reserve(reserved_by, datetime.now(UTC).isoformat(), note)
        with self.lock:
            self.connection.execute(
                "INSERT OR REPLACE INTO reserve VALUES (?, ?, ?, ?, ?)",
                (posting_id, pseudonym, *astuple(kept)),
            )
            self.connection.commit()
        return kept

    def remove_reserve(self, posting_id: str, pseudonym: str) -> bool:
        """Take a candidate out of a posting's reserves; whether one was."""
        with self.lock:
            cursor = self.connection.execute(
                "DELETE FROM reserve WHERE posting_id = ? AND pseudonym = ?",
                (posting_id, pseudonym),
            )
            self.connection.commit()
        return cursor.rowcount > 0

    def reserves(self, posting_id: str) -> dict[str, Reserve]:
        """The candidates set aside for a posting, by pseudonym."""
        with self.lock:
            rows = self.connection.execute(
                "SELECT pseudonym, reserved_by, reserved_at, note "
                "FROM reserve WHERE posting_id = ?",
                (posting_id,),
            ).fetchall()
        return {row[0]: Reserve(*row[1:]) for row in rows}
