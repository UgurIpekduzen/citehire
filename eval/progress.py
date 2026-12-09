"""One progress line for a long evaluation, flushed at once.

A run whose output goes to a file shows nothing until it ends if it only
prints a summary, and Python holds back a redirected output until the
buffer is full. `task follow` reads that file, so a long run prints one of
these lines after each unit of work (a pool, a probe) and flushes it.

A run started in a terminal has no output file to read, so the latest lines
are also kept in memory (`/dev/shm`) under the number of the process, and
removed when it ends. They hold labels and counts only. On a system without
that folder nothing is kept.
"""

import atexit
import os
import time
from collections import deque
from pathlib import Path

from src import system

# Linux keeps this folder in memory.
BOARD = Path("/dev/shm")
# As many lines as the view of `task follow` shows.
KEPT: deque[str] = deque(maxlen=25)


def board_of(pid: int, folder: Path | None = None) -> Path:
    """Return where the progress of a process is kept."""
    user = 0 if system.WINDOWS else os.getuid()
    name = f"citehire-progress-{user}-{pid}"
    return (folder or BOARD) / name


def remove(path: Path) -> None:
    """Take the kept lines away when the run ends."""
    path.unlink(missing_ok=True)


def publish(text: str) -> None:
    """Keep a line where `task follow` can read it; never stops a run."""
    # The view that reads these lines works on Linux only.
    if system.WINDOWS:
        return
    path = board_of(os.getpid())
    if not KEPT:
        atexit.register(remove, path)
    KEPT.append(text)
    # The folder is shared by every user: owner only, and no link followed.
    flags = os.O_WRONLY | os.O_CREAT | os.O_TRUNC | os.O_NOFOLLOW
    try:
        with os.fdopen(os.open(path, flags, 0o600), "w") as out:
            out.write("\n".join(KEPT) + "\n")
    except OSError:
        return


def line(label: str, done: int, total: int, started: float) -> str:
    """Write "label: done/total, h:mm:ss, about h:mm:ss left"."""
    spent = time.monotonic() - started
    left = spent / done * (total - done) if done else 0.0
    return (
        f"progress {label}: {done}/{total}, {clock(spent)} spent, "
        f"about {clock(left)} left"
    )


def clock(seconds: float) -> str:
    """Write a duration as h:mm:ss."""
    s = int(seconds)
    return f"{s // 3600}:{s % 3600 // 60:02d}:{s % 60:02d}"


def show(label: str, done: int, total: int, started: float) -> None:
    """Print one progress line, flush it and keep it for the view."""
    text = line(label, done, total, started)
    print(text, flush=True)
    publish(text)
