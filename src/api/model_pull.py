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
itself from a pinned address and checked by hash. One pull at a time for
each role; a second start while one runs answers the running one.

What it does not do: check the digest of what came (the start-up check on
the System page does that and says when the registry gave another build),
remove a model, or pull through a proxy of its own.
"""

import json
import threading
import urllib.error
import urllib.request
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
    state: str = "idle"  # idle, pulling, done or failed
    completed: int = 0
    total: int = 0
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
    """Run the pulls of the two models and keep their progress."""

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

    def states(self) -> dict[str, dict]:
        """Return the progress of each role's pull."""
        with self.lock:
            return {role: pull.out() for role, pull in self.pulls.items()}

    def start(self, role: str, wait: bool = False) -> dict:
        """Start pulling a role's model unless it is already being pulled.

        Args:
            role: `model`, `ocr` or `embedding`.
            wait: Run in this thread (tests) instead of a new one.

        Raises:
            KeyError: For a role that is not one of `ROLES`.
        """
        with self.lock:
            pull = self.pulls[role]
            if pull.state == "pulling":
                return pull.out()
            self.pulls[role] = pull = Pull(ROLES[role], state="pulling")
        if wait:
            self.run(role, pull)
        else:
            threading.Thread(
                target=self.run, args=(role, pull), daemon=True
            ).start()
        return pull.out()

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
