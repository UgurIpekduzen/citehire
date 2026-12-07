"""Tell a long measure when a person's request is using the model.

The model server answers one request at a time, so a measure of the
extraction that asks it again and again makes every judgement of a ranking
wait for a whole extraction: four CVs took 14.9 s alone and 177.1 s with a
measure running (`task eval-measure-load`, 2026-12-07). A request that uses
the model therefore holds a shared lock on one file (`config.MODEL_BUSY_PATH`,
the same for every API on the machine, as the model server is) for its whole
length, and a measure tries to take that lock exclusively before each of its
own requests: when it cannot, a person's request is on the model and it
waits.

Why a lock and not a mark file for each request: the operating system takes
a lock away when its process ends, however it ends, so a crashed API cannot
keep a measure waiting, and a request opens the file for reading only. The
trial of the traces a CV leaves (`eval/transit_leaks.py`) counts every
file a CV request opens for writing as a finding, and a mark file written
by the request would be one.

What it does not do: put a person first once the measure's own request has
begun (that one is finished, at most one extraction, 5 to 17 s), cover a
program that uses the model without holding the lock (a script run by
hand), or give the people a share of the time when they never stop asking.
"""

import fcntl
import os
import time
from collections.abc import Callable
from pathlib import Path

import config


def alive(pid: int) -> bool:
    """Say whether a process with this number is running."""
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        # It exists, owned by another user.
        return True
    return True


class Marks:
    """The lock of the requests that use the model."""

    def __init__(self, path: Path | None = None) -> None:
        """Keep the file and make it; tests give a path of their own.

        The file is made here, when the application starts, and never by a
        request: a request only opens it for reading.
        """
        self.path = path or config.MODEL_BUSY_PATH
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.touch(exist_ok=True)

    def enter(self) -> int:
        """Take a shared lock for a request that is starting; return its fd."""
        fd = os.open(self.path, os.O_RDONLY)
        fcntl.flock(fd, fcntl.LOCK_SH)
        return fd

    def leave(self, fd: int) -> None:
        """Give the lock back by closing the descriptor."""
        os.close(fd)

    def busy(self) -> bool:
        """Say whether a request holds the model now.

        Tries for the exclusive lock without waiting and lets it go at once;
        another process's shared lock, or this process's own on another
        descriptor, makes it fail.
        """
        try:
            fd = os.open(self.path, os.O_RDONLY)
        except FileNotFoundError:
            return False
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return True
        finally:
            os.close(fd)
        return False


class Hold:
    """A lock kept for the length of a `with` block."""

    def __init__(self, marks: Marks) -> None:
        """Keep the marks to lock."""
        self.marks = marks
        self.fd: int | None = None

    def __enter__(self) -> "Hold":
        """Take the lock."""
        self.fd = self.marks.enter()
        return self

    def __exit__(self, *_: object) -> None:
        """Give it back, however the block ended."""
        if self.fd is not None:
            self.marks.leave(self.fd)


def wait_while_busy(
    marks: Marks | None = None,
    poll: float = 2.0,
    sleep: Callable[[float], None] = time.sleep,
    say: Callable[[str], None] = print,
) -> float:
    """Wait until no request of a person is on the model; return the seconds.

    Says so once when it starts to wait and once when it goes on, in the
    form the System page reads (`waiting:` as the first word of the line).
    The seconds are counted from the polls, not from a clock, so a test
    with a stand-in `sleep` gets the same number.
    """
    marks = marks or Marks()
    if not marks.busy():
        return 0.0
    say("waiting: a person's request is using the model")
    waited = 0.0
    while marks.busy():
        sleep(poll)
        waited += poll
    say(f"resumed after {waited:.0f} s")
    return waited
