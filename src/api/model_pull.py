"""Download the application's models into the model server.

A model that is not on the model server was named on the System page with
the command that downloads it; a person now starts the download there
(decided 2026-12-04: the interface never sends a person to a command). The
API asks Ollama to pull the model (`POST /api/pull`, streamed) in a thread
of its own and keeps how far it got, which the page reads.

Only the models of `config` can be pulled: the route takes the role
(`model`, `ocr` or `embedding`), never a name, so a caller cannot make the
server fetch anything else. The two language models come through Ollama;
the retrieval model's files (`src/knowledge/e5.py`) are fetched by the API
itself from a pinned address and checked by hash.

One download runs at a time, in the order asked: a second one waits as
`queued` and starts when the one before it ends, done or failed. Two large
models at once filled the line with their connections and left the small
one almost still (seen 2026-12-18). A start for a role that is queued or
being pulled answers that pull.

What it does not do: check the digest of what came (the start-up check on
the System page does that and says when the registry gave another build),
remove a model, or pull through a proxy of its own.
"""

import json
import threading
import time
import urllib.error
import urllib.request
from collections import deque
from collections.abc import Callable, Iterator
from dataclasses import dataclass, field

import config
from src.knowledge import e5, retrieval_model

# The roles a page may ask for, each with the model it means.
ROLES = {
    "model": config.LLM_MODEL,
    "ocr": config.OCR_MODEL,
    "embedding": config.EMBED_REPOSITORY,
}

# A stream of the pull's progress lines (Ollama's JSON objects).
Stream = Callable[[str], Iterator[dict]]


def ollama_stream(name: str) -> Iterator[dict]:
    """Yield the progress lines of a pull from the model server.

    Raises:
        OSError: When the server cannot be reached or stops answering for
            `config.MODEL_PULL_IDLE_SECONDS`.
    """
    request = urllib.request.Request(
        config.OLLAMA_URL + "/api/pull",
        data=json.dumps({"model": name, "stream": True}).encode(),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(
        request, timeout=config.MODEL_PULL_IDLE_SECONDS
    ) as response:
        for line in response:
            if line.strip():
                yield json.loads(line)


def embedding_stream(name: str) -> Iterator[dict]:
    """Yield the progress lines of fetching the retrieval model's files."""
    del name  # the files are those of the configuration
    # A file of the right size and another content would be skipped.
    retrieval_model.clear_damaged()
    yield from e5.fetch()


@dataclass
class Pull:
    """How far the pull of one model got."""

    name: str
    state: str = "idle"  # idle, queued, pulling, done or failed
    completed: int = 0
    total: int = 0
    ended: float = 0.0  # when it was done, on the monotonic clock
    # The parts of the model, each with its bytes done and its size.
    parts: dict[str, tuple[int, int]] = field(default_factory=dict)

    def out(self) -> dict:
        """Return what the page is shown: no error text of the server."""
        return {
            "name": self.name,
            "state": self.state,
            "completed": self.completed,
            "total": self.total,
        }


class Puller:
    """Run the pulls of the models one at a time and keep their progress."""

    def __init__(
        self,
        stream: Stream = ollama_stream,
        embedding: Stream = embedding_stream,
    ) -> None:
        """Start with no pull; tests give stand-in streams."""
        self.streams = {
            "model": stream,
            "ocr": stream,
            "embedding": embedding,
        }
        self.lock = threading.Lock()
        self.pulls = {role: Pull(name) for role, name in ROLES.items()}
        self.waiting: deque[str] = deque()
        self.busy = False  # one thread is working through the queue

    def states(self) -> dict[str, dict]:
        """Return the progress of each role's pull."""
        with self.lock:
            return {role: pull.out() for role, pull in self.pulls.items()}

    def forget_lost(self, missing: set[str], checked: float) -> None:
        """Forget a finished pull whose model a later check did not find.

        A model removed or damaged after its download would otherwise stay
        `done`, and the page would offer no way to download it again.

        Args:
            missing: The roles whose model the check did not find.
            checked: When that check started (`time.monotonic`); a pull
                that ended after it is left alone, as the check could not
                see its model yet.
        """
        with self.lock:
            for role in missing:
                pull = self.pulls[role]
                if pull.state == "done" and pull.ended < checked:
                    self.pulls[role] = Pull(ROLES[role])

    def start(self, role: str, wait: bool = False) -> dict:
        """Put a role's model in line unless it is already there.

        Args:
            role: `model`, `ocr` or `embedding`.
            wait: Work through the queue in this thread (tests) instead of a
                new one.

        Raises:
            KeyError: For a role that is not one of `ROLES`.
        """
        with self.lock:
            pull = self.pulls[role]
            if pull.state in ("queued", "pulling"):
                return pull.out()
            self.pulls[role] = pull = Pull(ROLES[role], state="queued")
            self.waiting.append(role)
            if self.busy:
                return pull.out()
            self.busy = True
            # The first in line starts now, so the answer says so.
            pull.state = "pulling"
        if wait:
            self.drain()
        else:
            threading.Thread(target=self.drain, daemon=True).start()
        return pull.out()

    def drain(self) -> None:
        """Run the queued pulls in order until none is left."""
        while True:
            with self.lock:
                if not self.waiting:
                    self.busy = False
                    return
                role = self.waiting.popleft()
                pull = self.pulls[role]
                pull.state = "pulling"
            try:
                self.run(role, pull)
            except Exception:
                # A fault nobody foresaw must not leave the queue stuck.
                with self.lock:
                    pull.state = "failed"

    def run(self, role: str, pull: Pull) -> None:
        """Read the stream of a pull to its end and keep its progress."""
        try:
            for line in self.streams[role](pull.name):
                if "error" in line:
                    raise ValueError("the model server refused the pull")
                self.note(pull, line)
            with self.lock:
                # A stream that ends without its success line was cut.
                if pull.state == "pulling":
                    pull.state = "failed"
        except (OSError, ValueError, urllib.error.URLError, e5.EmbedError):
            with self.lock:
                pull.state = "failed"

    def note(self, pull: Pull, line: dict) -> None:
        """Add one progress line to the pull's counts."""
        digest, total = line.get("digest"), line.get("total")
        with self.lock:
            if digest and isinstance(total, int):
                done = line.get("completed", 0)
                pull.parts[digest] = (int(done or 0), total)
                pull.completed = sum(d for d, _ in pull.parts.values())
                pull.total = sum(t for _, t in pull.parts.values())
            if line.get("status") == "success":
                pull.state = "done"
                pull.ended = time.monotonic()
