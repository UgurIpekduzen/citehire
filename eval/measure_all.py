"""Run every extraction measure that can run here, one after the other.

The sets are the ones the System page starts (`src/api/measure_runs.SPECS`,
one list, so the page and this run can not drift apart); each is a process
of its own that appends its line to the history file. A set whose file is
not on this machine (the real postings, the postings of the looks of the
day) is skipped with a line saying so. At the end one line for each set
says what moved past the spread since the run before, which is what a
monthly run is for: a change of the model, of a rule or of the look of
postings shows here before anyone reads a posting wrong.

What it does not do: write the postings of the looks of the day (that asks
a cloud model and spends money: `task eval-posting-trends -- make`), judge
whether a move matters, or schedule itself. Needs the model server and the
GPU: `task measure-all`.
"""

import argparse
import subprocess
import sys
import time
from pathlib import Path

from eval import measure_history, progress
from src.api import measure_runs


def run_set(spec: measure_runs.Spec, history: Path) -> int:
    """Run one set as a process of its own and return its exit code."""
    argv = [sys.executable, *spec.argv, "--history", str(history)]
    return subprocess.run(argv, cwd=measure_runs.ROOT, check=False).returncode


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
        code = run_set(spec, args.history)
        if code == 0:
            ran.append(spec.name)
        else:
            failed += 1
            print(f"{spec.name}: failed with exit code {code}", flush=True)
    progress.show("sets", len(specs), len(specs), started)
    print("\n".join(summary(args.history, ran)))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
