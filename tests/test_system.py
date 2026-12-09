"""Tests of what the application asks of the operating system.

They run on the system they are run on: the same file checks the Linux
answers and the Windows ones.
"""

import os
import subprocess
import sys
import time

import pytest

from src import system

SLEEP = [sys.executable, "-c", "import time; time.sleep(60)"]


def opened(path):
    """Open a lock file for reading, as the application does."""
    path.touch()
    return os.open(path, os.O_RDONLY)


def test_shared_locks_do_not_bar_each_other(tmp_path):
    """Two readers hold the file while an exclusive try fails."""
    one, two, three = (opened(tmp_path / "a.lock") for _ in range(3))
    try:
        assert system.lock(one, shared=True, wait=False)
        assert system.lock(two, shared=True, wait=False)
        assert not system.lock(three, wait=False)
    finally:
        for fd in (one, two, three):
            os.close(fd)


def test_closing_gives_the_lock_back(tmp_path):
    """A closed descriptor no longer holds the file."""
    first = opened(tmp_path / "a.lock")
    assert system.lock(first, wait=False)
    os.close(first)
    second = opened(tmp_path / "a.lock")
    try:
        assert system.lock(second, wait=False)
    finally:
        os.close(second)


def test_a_locked_file_can_still_be_read(tmp_path):
    """The lock does not stop another reader of the file's content."""
    path = tmp_path / "a.lock"
    path.write_text("holder", encoding="utf-8")
    fd = os.open(path, os.O_RDONLY)
    try:
        assert system.lock(fd, wait=False)
        assert path.read_text(encoding="utf-8") == "holder"
    finally:
        os.close(fd)


def test_asking_after_a_process_leaves_it_running():
    """`alive` only asks; the process is the same before and after."""
    child = subprocess.Popen(SLEEP)
    try:
        assert system.alive(child.pid)
        born = system.born(child.pid)
        assert born and born == system.born(child.pid)
        assert child.poll() is None
    finally:
        child.kill()
        child.wait()


def test_an_ended_process_is_not_alive():
    """`end` ends the process and `alive` sees it."""
    child = subprocess.Popen(SLEEP)
    system.end(child.pid)
    child.wait(timeout=30)
    assert not system.alive(child.pid)


# Starts a process of its own, writes its number down and waits.
PARENT = """
import pathlib, subprocess, sys, time
child = subprocess.Popen(
    [sys.executable, "-c", "import time; time.sleep(60)"]
)
pathlib.Path(sys.argv[1]).write_text(str(child.pid))
time.sleep(60)
"""


@pytest.mark.skipif(
    not system.WINDOWS, reason="on Linux a run ends its own processes"
)
def test_ending_a_child_takes_its_processes(tmp_path):
    """Nothing a stopped measure started is left running."""
    note = tmp_path / "pid"
    parent = system.Child([sys.executable, "-c", PARENT, str(note)])
    deadline = time.monotonic() + 30
    while not (note.exists() and note.read_text()):
        assert time.monotonic() < deadline
        time.sleep(0.1)
    grandchild = int(note.read_text())
    assert system.alive(grandchild)
    parent.terminate()
    parent.wait(timeout=30)
    while system.alive(grandchild):
        assert time.monotonic() < deadline
        time.sleep(0.1)
