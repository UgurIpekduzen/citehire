"""Tests of the model downloads started on the System page.

The model server is a stand-in stream: no test reaches Ollama.
"""

import threading
import time
from collections.abc import Iterator
from pathlib import Path

import config
from src.api import model_pull
from src.knowledge import e5
from tests.test_api_m2 import AUTH, Env

LINES = [
    {"status": "pulling manifest"},
    {"status": "pulling a", "digest": "sha256:a", "total": 100},
    {
        "status": "pulling a",
        "digest": "sha256:a",
        "total": 100,
        "completed": 60,
    },
    {
        "status": "pulling b",
        "digest": "sha256:b",
        "total": 50,
        "completed": 50,
    },
    {
        "status": "pulling a",
        "digest": "sha256:a",
        "total": 100,
        "completed": 100,
    },
    {"status": "verifying sha256 digest"},
    {"status": "success"},
]


def finished(name: str) -> Iterator[dict]:
    """Yield the lines of a pull that goes to its end."""
    yield from LINES


def cut(name: str) -> Iterator[dict]:
    """Yield a pull that stops halfway, with no success line."""
    yield from LINES[:3]


def refused(name: str) -> Iterator[dict]:
    """Yield the error line of a model the registry does not have."""
    yield {"error": "pull model manifest: file does not exist"}


def unreachable(name: str) -> Iterator[dict]:
    """Fail as a model server that does not answer."""
    raise OSError("connection refused")
    yield {}


def damaged(name: str) -> Iterator[dict]:
    """Fail as a fetch whose file does not match its hash."""
    raise e5.EmbedError("does not match")
    yield {}


def test_counts_the_bytes_of_every_part() -> None:
    """A finished pull is done with the bytes of all its parts."""
    puller = model_pull.Puller(finished)
    puller.start("model", wait=True)
    state = puller.states()["model"]
    assert state == {
        "name": config.LLM_MODEL,
        "state": "done",
        "completed": 150,
        "total": 150,
    }


def test_a_cut_stream_is_failed() -> None:
    """A stream that ends before its success line is a failed pull."""
    puller = model_pull.Puller(cut)
    puller.start("ocr", wait=True)
    assert puller.states()["ocr"]["state"] == "failed"


def test_a_refusal_is_failed_without_its_text() -> None:
    """An error line fails the pull; the server's words are not shown."""
    puller = model_pull.Puller(refused)
    puller.start("model", wait=True)
    state = puller.states()["model"]
    assert state["state"] == "failed" and "error" not in state


def test_an_unreachable_server_is_failed() -> None:
    """A model server that cannot be reached fails the pull."""
    puller = model_pull.Puller(unreachable)
    puller.start("model", wait=True)
    assert puller.states()["model"]["state"] == "failed"


class Blocking:
    """A stream that waits for a gate before it ends, counting its calls."""

    def __init__(self, gate: threading.Event, calls: list) -> None:
        """Keep the gate and the list of calls."""
        self.gate = gate
        self.calls = calls

    def __call__(self, name: str) -> Iterator[dict]:
        """Wait at the gate, then finish."""
        self.calls.append(name)
        self.gate.wait(5)
        yield from LINES


def test_a_second_start_joins_the_running_pull() -> None:
    """Starting a role being pulled does not start another stream."""
    gate = threading.Event()
    calls = []

    puller = model_pull.Puller(Blocking(gate, calls))
    puller.start("model")
    assert puller.start("model")["state"] == "pulling"
    gate.set()
    assert len(calls) <= 1


def test_the_api_pulls_only_with_the_token(tmp_path: Path) -> None:
    """Starting a download needs the token; reading progress does not."""
    env = Env(tmp_path, pulls=model_pull.Puller(finished))
    with env.client:
        assert env.client.post("/models/model/pull").status_code == 401
        started = env.client.post("/models/ocr/pull", headers=AUTH)
        read = env.client.get("/models/pulls")
    env.store.close()
    assert started.status_code == 200
    assert started.json()["name"] == config.OCR_MODEL
    assert set(read.json()) == {"model", "ocr", "embedding"}


def test_the_api_takes_no_model_name(tmp_path: Path) -> None:
    """A role other than the two models is refused, not pulled."""
    env = Env(tmp_path, pulls=model_pull.Puller(finished))
    with env.client:
        reply = env.client.post("/models/llama3/pull", headers=AUTH)
    env.store.close()
    assert reply.status_code == 422


def test_the_embedding_role_uses_its_own_stream() -> None:
    """The retrieval model is fetched by the API, not asked of Ollama."""
    puller = model_pull.Puller(unreachable, embedding=finished)
    puller.start("embedding", wait=True)
    assert puller.states()["embedding"]["state"] == "done"


def test_a_damaged_embedding_file_fails_the_pull() -> None:
    """A file with the wrong hash ends the pull as failed."""
    puller = model_pull.Puller(finished, embedding=damaged)
    puller.start("embedding", wait=True)
    assert puller.states()["embedding"]["state"] == "failed"


class Recording:
    """A stream that notes what ran and what the others' states were."""

    def __init__(self) -> None:
        self.puller: model_pull.Puller | None = None
        self.seen: list[dict[str, str]] = []

    def __call__(self, name: str) -> Iterator[dict]:
        states = self.puller.states()
        self.seen.append({r: s["state"] for r, s in states.items()})
        # A second role asked while this one runs has to wait.
        if len(self.seen) == 1:
            self.puller.start("ocr")
            states = self.puller.states()
            self.seen.append({r: s["state"] for r, s in states.items()})
        yield from LINES


def test_a_second_model_waits_its_turn() -> None:
    """Only one pull runs; the other is queued and runs after it."""
    stream = Recording()
    stream.puller = model_pull.Puller(stream)
    stream.puller.start("model", wait=True)
    assert stream.seen[1]["model"] == "pulling"
    assert stream.seen[1]["ocr"] == "queued"
    assert stream.seen[2]["model"] == "done"
    assert stream.puller.states()["ocr"]["state"] == "done"


def test_a_failed_pull_does_not_block_the_next() -> None:
    """The queue goes on after a pull that failed."""
    puller = model_pull.Puller(unreachable, embedding=finished)
    puller.start("model", wait=True)
    puller.start("embedding", wait=True)
    assert puller.states()["embedding"]["state"] == "done"


def broken(name: str) -> Iterator[dict]:
    """Fail in a way the puller does not name."""
    raise RuntimeError("unforeseen")
    yield {}


def test_an_unforeseen_fault_frees_the_queue() -> None:
    """The pull is failed and a later one still starts."""
    puller = model_pull.Puller(broken, embedding=finished)
    puller.start("model", wait=True)
    puller.start("embedding", wait=True)
    assert puller.states()["model"]["state"] == "failed"
    assert puller.states()["embedding"]["state"] == "done"


def test_a_lost_model_can_be_pulled_again() -> None:
    """A check after the download that finds nothing forgets `done`."""
    puller = model_pull.Puller(finished, embedding=finished)
    puller.start("model", wait=True)
    puller.forget_lost({"model"}, time.monotonic())
    assert puller.states()["model"]["state"] == "idle"


def test_a_check_from_before_the_end_is_ignored() -> None:
    """A check that started before the pull ended proves nothing."""
    puller = model_pull.Puller(finished, embedding=finished)
    checked = time.monotonic()
    puller.start("model", wait=True)
    puller.forget_lost({"model"}, checked)
    assert puller.states()["model"]["state"] == "done"
