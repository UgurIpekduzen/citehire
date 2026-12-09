"""Open a file to other accounts, so that a test can see it closed."""

import subprocess
from pathlib import Path

from src import system

# The identifier of "everybody", the same in every language of Windows.
EVERYBODY = "*S-1-1-0"


def open_to_others(path: Path, mode: int = 0o644) -> None:
    """Let other accounts read a file, or what a folder will hold."""
    if not system.WINDOWS:
        path.chmod(mode | (0o111 if path.is_dir() else 0))
        return
    rights = "(OI)(CI)(R)" if path.is_dir() else "(R)"
    subprocess.run(
        ["icacls", str(path), "/grant", f"{EVERYBODY}:{rights}"],
        check=True,
        stdout=subprocess.DEVNULL,
    )
