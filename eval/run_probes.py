"""Measure the requirement judgement on the probe set, both ways of asking.

Each labeled probe (a short CV with expected statuses, see eval/probes.py)
is judged, one call per requirement, `--repeat` times. The run reports,
with the number of cells behind it:

- accuracy: the share of cells whose status is the expected one;
- the confusion of expected against given status;
- how often an answer was not used as given (see requirement_match);
- how often the same cell got the same status on every repeat;
- the time per probe.

A probe is a hard case, so the numbers say where a way of asking fails;
they are not an estimate of accuracy on ordinary CVs.

Needs the model server (`task up`). Run `uv run python -m eval.run_probes`.
"""

import argparse
import statistics
import sys
import time
from collections import Counter
from dataclasses import dataclass, field
from functools import partial

from eval import probes, progress
from src.knowledge import requirement_match

JUDGES = {
    "each": requirement_match.judge_each,
    "review": partial(requirement_match.judge_each, review=True),
}


@dataclass
class Tally:
    """What one way of asking did on the probes."""

    right: int = 0
    total: int = 0
    confusion: Counter = field(default_factory=Counter)
    notes: Counter = field(default_factory=Counter)
    seconds: list[float] = field(default_factory=list)
    given: dict[tuple[str, str], list[str]] = field(default_factory=dict)
    wrong: list[str] = field(default_factory=list)


def judge_probe(
    method: str, probe: probes.Probe, tally: Tally, judge=None
) -> None:
    """Judge one probe in one way and add the result to the tally."""
    ask = judge or JUDGES[method]
    requirements = [cell.requirement for cell in probe.cells]
    result = ask(requirements, probe.cv_text)
    tally.seconds.append(result.seconds)
    for cell, judgement in zip(probe.cells, result.judgements, strict=True):
        tally.total += 1
        tally.right += judgement.status == cell.expected
        tally.confusion[(cell.expected, judgement.status)] += 1
        key = (probe.id, cell.requirement.skill)
        tally.given.setdefault(key, []).append(judgement.status)
        if judgement.note:
            tally.notes[judgement.note.split(":")[-1].strip()] += 1
        if judgement.status != cell.expected:
            tally.wrong.append(
                f"{probe.id} {cell.requirement.skill}: expected "
                f"{cell.expected}, got {judgement.status}"
            )


def evaluate(
    method: str, labeled: list[probes.Probe], repeat: int, judge=None
) -> Tally:
    """Judge every probe `repeat` times in one way."""
    tally = Tally()
    total, started = repeat * len(labeled), time.monotonic()
    for turn in range(repeat):
        for number, probe in enumerate(labeled, start=1):
            judge_probe(method, probe, tally, judge)
            progress.show(
                f"probes {method}",
                turn * len(labeled) + number,
                total,
                started,
            )
    return tally


def report(method: str, tally: Tally, repeat: int) -> list[str]:
    """Write the lines of one way's result."""
    cells = tally.total // repeat
    stable = sum(len(set(v)) == 1 for v in tally.given.values())
    lines = [
        f"\n{method}: accuracy {tally.right / tally.total:.3f} "
        f"({tally.right}/{tally.total} judgements, {cells} cells x "
        f"{repeat} repeats)",
        f"  same status on every repeat: {stable} of {len(tally.given)} cells",
        f"  time per probe: {statistics.mean(tally.seconds):.2f} s",
        f"  answers not used as given: {dict(tally.notes)}",
        "  expected -> given (count):",
    ]
    for (expected, given), count in sorted(tally.confusion.items()):
        mark = "  " if expected == given else "x "
        lines.append(f"    {mark}{expected:8} -> {given:8} {count}")
    first_wrong = list(dict.fromkeys(tally.wrong))
    if first_wrong:
        lines.append("  wrong cells:")
        lines += [f"    {item}" for item in first_wrong]
    return lines


def main(argv: list[str] | None = None) -> int:
    """Run the probes and print the report."""
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--repeat", type=int, default=2)
    parser.add_argument(
        "--method",
        choices=["each", "review", "both"],
        default="each",
        help="each: the plain judge; review: with the critic's second "
        "question; both: one after the other",
    )
    args = parser.parse_args(argv)
    labeled = [p for p in probes.load() if p.status == "labeled"]
    if not labeled:
        print("No labeled probes.")
        return 1
    cells = sum(len(p.cells) for p in labeled)
    print(f"{len(labeled)} probes, {cells} cells, repeat {args.repeat}")
    methods = list(JUDGES) if args.method == "both" else [args.method]
    for method in methods:
        tally = evaluate(method, labeled, args.repeat)
        print("\n".join(report(method, tally, args.repeat)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
