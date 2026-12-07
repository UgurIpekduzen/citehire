"""How much a running extraction measure slows a ranking on the same model.

The System page starts a measure on the model server the ranking uses, and
the page says both slow down. This puts a number on it: a ranking of four
made-up backend CVs (the demo set, its header with the identity lines taken
off) is timed alone, then while a measure of the extraction runs in a
process of its own, then alone again. The two alone phases bracket the
loaded one, so a slow drift of the machine (heat, a cache) is not taken for
load.

Since 2026-12-07 the ranking holds the lock an API holds
(`src/model_busy.py`) and the measure gives way to it;
`measure_load_before.md` is the run of the same day before it did, 11.9
times as slow.

What it does not do: measure the other direction (how much the ranking
slows the measure), a ranking of a real pool, or another GPU. One run on one
machine is a number for that machine. Needs the model server and the GPU:
`task eval-measure-load`; it writes `eval/results/measure_load.md`.
"""

import statistics
import subprocess
import sys
import time
from pathlib import Path

from eval import demo_set, progress
from src import model_busy
from src.knowledge import ranking
from src.knowledge.job_posting import Requirement

ROOT = Path(__file__).resolve().parent.parent
REPORT = ROOT / "eval" / "results" / "measure_load.md"
# Rankings in each phase. Three alone before, three loaded, three alone
# after: enough to see a gap larger than the spread of the model.
RUNS = 3
POOL = 4


def pool() -> tuple[str, list[Requirement], list[ranking.Candidate]]:
    """Return the backend posting, its requirements and four clean CVs."""
    posting = next(p for p in demo_set.POSTINGS if p.key == "backend")
    requirements = [
        Requirement(skill=s, importance=i, min_years=y, quote=q)
        for s, i, y, q in posting.requirements
    ]
    cvs = [
        c
        for c in demo_set.CANDIDATES
        if c.posting == "backend" and not c.refused and not c.duplicate_of
    ][:POOL]
    # The header holds the made-up identity lines; the model never sees them
    # in the application either.
    candidates = [
        ranking.Candidate(c.key, c.text.split("\n\n", 1)[1]) for c in cvs
    ]
    return posting.text, requirements, candidates


def timed_ranking(
    posting: str,
    requirements: list[Requirement],
    candidates: list[ranking.Candidate],
) -> float:
    """Return the seconds one ranking of the pool takes."""
    started = time.monotonic()
    # The lock the API holds for a ranking, so a measure gives way to it.
    with model_busy.Hold(model_busy.Marks()):
        ranking.rank_pool(posting, requirements, candidates)
    return time.monotonic() - started


def start_measure(history: Path) -> subprocess.Popen:
    """Start a long extraction measure whose line goes to a spare file."""
    return subprocess.Popen(
        [
            sys.executable,
            "-m",
            "eval.run_extraction",
            "--path",
            "eval/postings_general.jsonl",
            "--label",
            "load",
            "--repeat",
            "30",
            "--history",
            str(history),
        ],
        cwd=ROOT,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )


def table(
    before: list[float], loaded: list[float], after: list[float]
) -> list[str]:
    """Write the times of each phase and the slowdown of the loaded one."""
    alone = statistics.mean(before + after)
    busy = statistics.mean(loaded)
    lines = ["phase    seconds for each ranking             mean"]
    for name, values in (
        ("before", before),
        ("loaded", loaded),
        ("after", after),
    ):
        cells = " ".join(f"{v:6.1f}" for v in values)
        lines.append(f"{name:8} {cells:36} {statistics.mean(values):6.1f}")
    lines.append(
        f"loaded over alone: {busy / alone:.2f} times "
        f"({busy:.1f} s against {alone:.1f} s)"
    )
    return lines


def main() -> int:
    """Time the three phases, print the table and write the report."""
    posting, requirements, candidates = pool()
    total = RUNS * 3 + 1
    started = time.monotonic()
    # The first ranking loads the model and is not counted.
    timed_ranking(posting, requirements, candidates)
    progress.show("rankings", 1, total, started)
    done = 1
    phases: dict[str, list[float]] = {"before": [], "loaded": [], "after": []}
    history = Path("/tmp/measure-load-history.jsonl")
    measure = None
    try:
        for name in phases:
            if name == "loaded":
                measure = start_measure(history)
                # Let the measure get its first posting to the model.
                time.sleep(20)
            for _ in range(RUNS):
                phases[name].append(
                    timed_ranking(posting, requirements, candidates)
                )
                done += 1
                progress.show("rankings", done, total, started)
            if name == "loaded" and measure is not None:
                measure.terminate()
                measure.wait(timeout=30)
                measure = None
    finally:
        if measure is not None:
            measure.terminate()
    lines = table(phases["before"], phases["loaded"], phases["after"])
    print("\n".join(lines))
    REPORT.write_text(
        "# Ranking time while a measure runs and gives way\n\n"
        "A ranking of four made-up backend CVs, alone, with an extraction "
        "measure running on the same model, and alone again "
        "(`eval/measure_load.py`).\n\n```\n" + "\n".join(lines) + "\n```\n",
        encoding="utf-8",
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
