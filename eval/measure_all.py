"""Run every extraction measure that can run here, one after the other.

The sets are the ones the System page starts (`src/api/measure_runs.SPECS`,
one list, so the page and this run can not drift apart); each is a process
of its own that appends its line to the history file. A set whose file is
not on this machine (the real postings, the postings of the looks of the
day) is skipped with a line saying so. At the end one line for each set
says what moved past the spread since the run before, which is what a
monthly run is for: a change of the model, of a rule or of the look of
postings shows here before anyone reads a posting wrong. The button that
measures every set on the System page starts this run too, and reads the
line printed before each set to say which one is measured.

What it does not do: write the postings of the looks of the day (that asks
a cloud model and spends money: `task eval-posting-trends -- make`), judge
whether a move matters, or schedule itself. Needs the model server and the
GPU: `task measure-all`.
"""

import argparse
import os
import signal
import subprocess
import sys
import time
from pathlib import Path

from eval import measure_history, progress
from src.api import measure_runs


def run_set(spec: measure_runs.Spec, history: Path) -> int:
    """Run one set as a process of its own and return its exit code.

    The child is ended when this process is (the page's stop button sends
    it a signal), or it would go on measuring with nobody to read it.
    """
    argv = [sys.executable, *spec.argv, "--history", str(history)]
    child = subprocess.Popen(argv, cwd=measure_runs.ROOT)
    try:
        return child.wait()
    finally:
        if child.poll() is None:
            child.terminate()
            child.wait(timeout=30)


def end_on_signal(signum: int, frame: object) -> None:
    """Turn a stop signal into an exit, so the `finally` blocks run."""
    sys.exit(128 + signum)


def summary(history: Path, names: list[str]) -> list[str]:
    """Write one block of lines for each set that was run."""
    records = measure_history.load(history)
    lines = []
    for name in names:
        before, after = measure_history.last_two(records, name)
        if after is None:
            lines.append(f"{name}: no run in the history")
        elif before is None:
            lines.append(
                f"{name}: first run, precision {after.precision:.3f}, "
                f"recall {after.recall:.3f}"
            )
        else:
            lines.append(f"{name}:")
            lines += [
                f"  {line}" for line in measure_history.compare(before, after)
            ]
    return lines


def main(argv: list[str] | None = None) -> int:
    """Run the sets, print a progress line for each and the changes."""
    cli = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    cli.add_argument(
        "--history", type=Path, default=measure_history.HISTORY_PATH
    )
    args = cli.parse_args(argv)
    lock = measure_runs.Lock(args.history.with_name("measure-run.lock"))
    if not lock.take(os.getpid(), "all"):
        print("another measure is running: this one does not start")
        return 3
    signal.signal(signal.SIGTERM, end_on_signal)
    try:
        return run_all(args.history)
    finally:
        lock.release(os.getpid())


def run_all(history: Path) -> int:
    """Run every set that can run here and print what moved."""
    specs = list(measure_runs.SPECS.values())
    started = time.monotonic()
    ran: list[str] = []
    failed = 0
    for done, spec in enumerate(specs):
        progress.show("sets", done, len(specs), started)
        if spec.needs is not None and not spec.needs.exists():
            print(f"{spec.name}: skipped, its file is not on this machine")
            continue
        print(f"{spec.name}: started", flush=True)
        code = run_set(spec, history)
        if code == 0:
            ran.append(spec.name)
        else:
            failed += 1
            print(f"{spec.name}: failed with exit code {code}", flush=True)
    progress.show("sets", len(specs), len(specs), started)
    print("\n".join(summary(history, ran)))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
