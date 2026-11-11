"""Make a data file readable by its owner only.

The identity store and the API's repository are encrypted, but a file with
the passphrase's protection should also not be open to every user of the
machine: a copy of it is the first thing an attacker would take. A new file
is created empty with owner-only permissions before the database opens it
(so it is never readable by others, even for a moment), and an existing
file that others could read is closed.

What it does not do: change the folder, encrypt anything, or protect
against the owner's own processes.
"""

import os
from pathlib import Path

OWNER_ONLY = 0o600


def prepare(path: Path) -> bool:
    """Make the file at a path owner-only, creating it empty if it is new.

    Returns:
        True when an existing file was readable by others and was closed.
    """
    if not path.exists():
        os.close(os.open(path, os.O_CREAT | os.O_WRONLY, OWNER_ONLY))
        return False
    mode = path.stat().st_mode & 0o777
    if mode & 0o077:
        path.chmod(mode & 0o700)
        return True
    return False
