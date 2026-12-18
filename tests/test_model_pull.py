"""Tests of the model downloads started on the System page.

The model server is a stand-in stream: no test reaches Ollama.
"""

import threading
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
