"""Tests for the lock that makes a measure give way to a person."""

import subprocess
import sys
import time
from pathlib import Path

from src import model_busy as mb


def marks(tmp_path: Path) -> mb.Marks:
    """Return marks over a file in a temporary folder."""
    return mb.Marks(tmp_path / "busy.lock")


HOLDER = (
    "import sys, time\n"
    "from pathlib import Path\n"
    "from src import model_busy as mb\n"
    "held = mb.Marks(Path(sys.argv[1]))\n"
    "held.enter()\n"
    "print('held', flush=True)\n"
    "time.sleep(60)\n"
)


def test_a_hold_locks_while_it_lasts(tmp_path: Path) -> None:
    """The model is busy inside the block and free after it."""
    held = marks(tmp_path)
    assert not held.busy()
    with mb.Hold(held):
        assert held.busy()
    assert not held.busy()


def test_the_lock_goes_when_the_block_fails(tmp_path: Path) -> None:
    """An error inside the block does not keep the model busy."""
    held = marks(tmp_path)
    try:
        with mb.Hold(held):
            raise ValueError("a model error")
    except ValueError:
        pass
    assert not held.busy()


def test_two_holds_are_two_locks(tmp_path: Path) -> None:
    """The model is free only when every request has ended."""
    held = marks(tmp_path)
    with mb.Hold(held):
        with mb.Hold(held):
            pass
        assert held.busy()
    assert not held.busy()


def test_a_process_that_ends_gives_the_lock_back(tmp_path: Path) -> None:
    """A crashed API cannot keep a measure waiting for ever."""
    path = tmp_path / "busy.lock"
    mb.Marks(path)
    child = subprocess.Popen(
        [sys.executable, "-c", HOLDER, str(path)],
        stdout=subprocess.PIPE,
        text=True,
    )
    try:
        assert child.stdout.readline().strip() == "held"
        assert mb.Marks(path).busy()
    finally:
        child.kill()
        child.wait()
    deadline = time.monotonic() + 5
    while mb.Marks(path).busy() and time.monotonic() < deadline:
        time.sleep(0.05)
    assert not mb.Marks(path).busy()


def test_a_request_only_opens_the_file_for_reading(tmp_path: Path) -> None:
    """The trial of the traces counts a write by a request as a finding."""
    held = marks(tmp_path)
    before = held.path.stat().st_mtime_ns
    with mb.Hold(held):
        pass
    assert held.path.stat().st_mtime_ns == before


class Request:
    """A person's request that ends at the second poll of the wait."""

    def __init__(self, held: mb.Marks) -> None:
        """Take the lock the request holds."""
        self.held = held
        self.fd = held.enter()
        self.slept: list[float] = []

    def __call__(self, seconds: float) -> None:
        """Count a nap and end the request at the second one."""
        self.slept.append(seconds)
        if len(self.slept) == 2:
            self.held.leave(self.fd)


def test_waiting_ends_when_the_request_ends(tmp_path: Path) -> None:
    """The wait polls until the person's request is done and says so."""
    held = marks(tmp_path)
    said: list[str] = []
    nap = Request(held)
    waited = mb.wait_while_busy(held, poll=5, sleep=nap, say=said.append)
    assert waited == 10
    assert said[0].startswith("waiting:")
    assert said[1] == "resumed after 10 s"


def test_no_wait_when_the_model_is_free(tmp_path: Path) -> None:
    """A free model costs nothing and says nothing."""
    said: list[str] = []
    waited = mb.wait_while_busy(marks(tmp_path), say=said.append)
    assert (waited, said) == (0.0, [])
