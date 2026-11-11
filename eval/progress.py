"""One progress line for a long evaluation, flushed at once.

A run whose output goes to a file shows nothing until it ends if it only
prints a summary, and Python holds back a redirected output until the
buffer is full. `task follow` reads that file, so a long run prints one of
these lines after each unit of work (a pool, a probe) and flushes it.
"""

import time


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
    """Print one progress line and flush it."""
    print(line(label, done, total, started), flush=True)
