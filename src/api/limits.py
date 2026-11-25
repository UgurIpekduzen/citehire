"""A window of failed attempts, for a route whose only credential is a secret.

`POST /applications/withdraw` takes no token: the code a candidate was given
is the credential. A code of 72 bits cannot be guessed in any useful time,
but nothing stopped a program from trying without end, so the route counts
its failed attempts and, when too many fall in one window, refuses every
attempt (a right code too: a refusal that depended on the code would tell a
guesser it was close).

Every request reaches the API from the loopback, so the count is for the
route as a whole, not for a client. That has a price: someone who fills the
window keeps a real candidate from withdrawing until the window moves on.
The count is in memory and starts again when the process restarts.

What it does not do: tell one client from another, or keep its count across
a restart.
"""

import math
import threading
import time
from collections import deque
from collections.abc import Callable


class AttemptWindow:
    """Count failed attempts in a sliding window and say when to wait."""

    def __init__(
        self,
        limit: int,
        seconds: float,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        """Allow `limit` failures in `seconds`; tests replace `clock`."""
        self.limit = limit
        self.seconds = seconds
        self.clock = clock
        self.failures: deque[float] = deque()
        self.lock = threading.Lock()

    def forget_old(self, now: float) -> None:
        """Drop the failures that have left the window."""
        while self.failures and now - self.failures[0] >= self.seconds:
            self.failures.popleft()

    def wait(self) -> int:
        """Return the seconds to wait before an attempt is looked at, or 0."""
        with self.lock:
            now = self.clock()
            self.forget_old(now)
            if len(self.failures) < self.limit:
                return 0
            return max(1, math.ceil(self.failures[0] + self.seconds - now))

    def fail(self) -> bool:
        """Count a failed attempt; True when this one filled the window.

        Only an attempt that was looked at can fail: while the window is full
        `wait` refuses first, so a flood does not lengthen its own block.
        """
        with self.lock:
            now = self.clock()
            self.forget_old(now)
            self.failures.append(now)
            return len(self.failures) == self.limit
