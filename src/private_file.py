"""Make a data file readable by its owner only.

The identity store and the API's repository are encrypted, but a file with
the passphrase's protection should also not be open to every user of the
machine: a copy of it is the first thing an attacker would take. A new file
is created empty with owner-only permissions before the database opens it
(so it is never readable by others, even for a moment), and an existing
file that others could read is closed. On Linux this is the permission
bits, on Windows the access list of the file (`src/windows_access.py`).

What it does not do: change the folder, encrypt anything, or protect
against the owner's own processes. On Windows a file that a database
adds next to its own takes the access of the folder, not of the database;
what such a file holds is encrypted.
"""

import os
from pathlib import Path

from src import system

if system.WINDOWS:
    from src import windows_access

OWNER_ONLY = 0o600


def exposed(path: Path) -> bool:
    """Say whether other users of the machine may open the file."""
    if system.WINDOWS:
        return windows_access.others_can_use(path)
    return bool(path.stat().st_mode & 0o077)


def restrict(path: Path) -> None:
    """Close the file to everybody but its owner."""
    if system.WINDOWS:
        windows_access.keep_to_owner(path)
    else:
        path.chmod(path.stat().st_mode & 0o700)


def prepare(path: Path) -> bool:
    """Make the file at a path owner-only, creating it empty if it is new.

    Returns:
        True when an existing file was readable by others and was closed.
    """
    if not path.exists():
        os.close(os.open(path, os.O_CREAT | os.O_WRONLY, OWNER_ONLY))
        # Windows takes no mode at creation: close it while it is empty.
        restrict(path)
        return False
    if exposed(path):
        restrict(path)
        return True
    return False
