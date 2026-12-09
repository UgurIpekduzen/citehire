"""The memory reader of the trial: it finds a value and only that value."""

import subprocess
import sys
from pathlib import Path

import pytest

from eval import transit_memory
from src import system

LINUX_ONLY = pytest.mark.skipif(
    system.WINDOWS, reason="the memory of a process is read through /proc"
)

HOLD = (
    "import sys; v = sys.stdin.readline().strip(); "
    "print('ready', flush=True); sys.stdin.read()"
)


@LINUX_ONLY
def test_the_reader_finds_a_value_in_another_process() -> None:
    """A child holding a string is found; a string it never saw is not."""
    child = subprocess.Popen(
        [sys.executable, "-c", HOLD],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        text=True,
    )
    try:
        child.stdin.write("held-value-" + "z" * 12 + "\n")
        child.stdin.flush()
        child.stdout.readline()
        groups = {
            "held": transit_memory.forms("held-value-" + "z" * 12),
            "other": transit_memory.forms("never-seen-" + "y" * 12),
        }
        found = transit_memory.count_in(child.pid, groups)
    finally:
        child.stdin.close()
        child.wait(timeout=30)
    assert found["held"] >= 1
    assert found["other"] == 0


SHARED = (
    "import mmap, sys; m = mmap.mmap(-1, 1 << 16); m[:5] = b'held!'; "
    "print('ready', flush=True); sys.stdin.read()"
)


@LINUX_ONLY
def test_the_reader_includes_shared_mappings() -> None:
    """A writable shared mapping is among the regions that are read."""
    child = subprocess.Popen(
        [sys.executable, "-c", SHARED],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        text=True,
    )
    try:
        child.stdout.readline()
        wanted = []
        for line in Path(f"/proc/{child.pid}/maps").read_text().splitlines():
            fields = line.split()
            if fields[1] == "rw-s" and "zero" in line:
                low, high = fields[0].split("-")
                wanted.append((int(low, 16), int(high, 16)))
        read = transit_memory.regions(child.pid)
    finally:
        child.stdin.close()
        child.wait(timeout=30)
    assert wanted
    assert all(region in read for region in wanted)
