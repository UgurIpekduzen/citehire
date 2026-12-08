"""Let one request do a piece of work while the others wait for it.

The interface can ask for the same ranking again while the first request is
still running (a person leaves the shortlist and comes back, and the
development server asks twice on its own). Each request used to judge the
same CVs beside the others: six of them were seen on 2026-12-08, and the
model answers them one after the other.

Holds the threads of one API process only. A second process on the same
database is not held back.
"""

import threading
from collections.abc import Hashable


class OneAtATime:
    """A lock for each piece of work, made when it is first asked for.

    The locks are not removed: there is at most one for each CV of each
    posting that was judged since the API started.
    """

    def __init__(self) -> None:
        """Start with no locks."""
        self.guard = threading.Lock()
        self.locks: dict[Hashable, threading.Lock] = {}

    def of(self, key: Hashable) -> threading.Lock:
        """Return the lock of a piece of work, to hold with `with`."""
        with self.guard:
            return self.locks.setdefault(key, threading.Lock())
