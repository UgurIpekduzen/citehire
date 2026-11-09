"""Experiment: does SQLCipher work here, and does it keep identity off disk?

An identity record made of fake values (Faker canaries) is written to a
SQLCipher database and, as a control, to a plain SQLite database. Then:

- the raw bytes of each file are searched for the canary values;
- the encrypted file is opened without a key, with a wrong key and with
  the right key;
- opening with the key is timed.

The control must show the plaintext; otherwise an empty search of the
encrypted file would prove nothing. Canary values are never printed.

Everything happens in a temporary folder that is deleted afterwards.
Run with `uv run python -m eval.experiments.sqlcipher_check`.
"""

import secrets
import sqlite3
import sys
import tempfile
import time
from dataclasses import dataclass
from pathlib import Path

import sqlcipher3

from eval.experiments.phoenix_check import Canaries, make_canaries

# The first 16 bytes of every plain SQLite file. An encrypted file must not
# start with them: they would tell anyone what kind of file it is.
PLAIN_HEADER = b"SQLite format 3\x00"

SCHEMA = (
    "CREATE TABLE identity ("
    "code TEXT PRIMARY KEY, name TEXT, email TEXT, phone TEXT)"
)


@dataclass(frozen=True)
class Check:
    """One expectation of the experiment and what was observed."""

    name: str
    expected: str
    observed: str

    @property
    def ok(self) -> bool:
        """Tell whether the observation matches the expectation."""
        return self.expected == self.observed


def create_store(
    module, path: Path, canaries: Canaries, key: str | None
) -> None:
    """Write one identity record into a new database file.

    Args:
        module: sqlite3 or sqlcipher3; both have the same interface.
        path: Where to create the database.
        canaries: The fake identity to store.
        key: The passphrase for SQLCipher; None for a plain database.
    """
    connection = module.connect(str(path))
    if key is not None:
        # The key is hex text made here, so it cannot hold a quote.
        connection.execute(f"PRAGMA key = '{key}'")
    connection.execute(SCHEMA)
    connection.execute(
        "INSERT INTO identity VALUES (?, ?, ?, ?)",
        ("C-1042", canaries.name, canaries.email, canaries.phone),
    )
    connection.commit()
    connection.close()


def leaks(path: Path, canaries: Canaries) -> int:
    """Count the canary values found in the raw bytes of a file."""
    data = path.read_bytes()
    return sum(data.count(value.encode()) for value in canaries.values())


def read_email(path: Path, key: str | None) -> str:
    """Open the file with SQLCipher and read the stored e-mail address.

    Returns:
        The address, or the short error text when the file cannot be read.
        The error text of SQLCipher holds no stored content.
    """
    connection = sqlcipher3.connect(str(path))
    try:
        if key is not None:
            connection.execute(f"PRAGMA key = '{key}'")
        row = connection.execute("SELECT email FROM identity").fetchone()
        return row[0]
    except sqlcipher3.DatabaseError as error:
        return f"error: {error}"
    finally:
        connection.close()


def run_checks(directory: Path) -> tuple[list[Check], float]:
    """Run the whole experiment inside a folder.

    Args:
        directory: A folder for the two database files.

    Returns:
        The checks, and the time in milliseconds it took to open the
        encrypted database with the key and read one row.
    """
    canaries = make_canaries()
    key = secrets.token_hex(32)
    encrypted = directory / "identity.db"
    plain = directory / "identity_plain.db"
    create_store(sqlcipher3, encrypted, canaries, key)
    create_store(sqlite3, plain, canaries, None)

    started = time.perf_counter()
    with_key = read_email(encrypted, key)
    milliseconds = (time.perf_counter() - started) * 1000

    version = sqlcipher3.connect(":memory:")
    version.execute("PRAGMA key = 'x'")
    cipher = version.execute("PRAGMA cipher_version").fetchone()
    version.close()

    checks = [
        Check("SQLCipher is present", "True", str(bool(cipher and cipher[0]))),
        Check(
            "encrypted file has no plain SQLite header",
            "True",
            str(not encrypted.read_bytes().startswith(PLAIN_HEADER)),
        ),
        Check(
            "canary values found in the encrypted file",
            "0",
            str(leaks(encrypted, canaries)),
        ),
        Check(
            "control: plain file shows the canary values",
            "True",
            str(leaks(plain, canaries) > 0),
        ),
        Check(
            "no key: the file cannot be read",
            "True",
            str(read_email(encrypted, None).startswith("error:")),
        ),
        Check(
            "wrong key: the file cannot be read",
            "True",
            str(
                read_email(encrypted, secrets.token_hex(32)).startswith(
                    "error:"
                )
            ),
        ),
        Check(
            "right key: the stored address comes back",
            canaries.email,
            with_key,
        ),
    ]
    return checks, milliseconds


def main() -> int:
    """Run the experiment, print the result and return the exit code."""
    with tempfile.TemporaryDirectory() as folder:
        checks, milliseconds = run_checks(Path(folder))
    for check in checks:
        mark = "ok  " if check.ok else "FAIL"
        # Only the outcome is printed: the expected and observed values of
        # the last check are identity.
        print(f"{mark} {check.name}")
    print(f"open with key and read one row: {milliseconds:.1f} ms")
    return 0 if all(check.ok for check in checks) else 1


if __name__ == "__main__":
    sys.exit(main())
