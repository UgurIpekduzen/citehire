"""Does reading only the lines near a requirement keep the judgement right?

The judgement reads a CV that does not fit the window in parts
(`src/knowledge/retrieval.py`). This compares, on CVs that do fit, the whole
CV with the parts, so the whole CV is the reference for what the parts lose:

- the format set's cells with expected statuses, on the three long shapes
  (the hand-written CVs with eight older jobs added, about 2400 characters,
  `eval/chunk_retrieval.py`): accuracy against the expected status, the
  answers the quote check dropped, the prompt size and the seconds of a CV,
  and the cells that were right whole and wrong in parts (retrieval missed
  the evidence, so the status is unknown);
- the format set's ranking part (eight CVs of one field, graded) in the same
  long shapes: nDCG@5 whole and in parts;
- a CV past the window (about 13,000 characters), which the whole way
  refuses: its statuses in parts against the expected ones, and the time.

Parts are compared at two budgets of characters, `config.RETRIEVAL_BUDGET_
CHARS` (the setting) and half of it. The dev side only is read; a CV that
fits the window is never read in parts by the application, so the dev
ranking examples of the golden set, which are short, are not changed by
this and are measured by `task eval-match`.

What this does not do: use real CVs, Turkish ones or scanned ones; the long
CVs are made-up with neutral older jobs, so the lines near a requirement
are found more easily than in a CV full of similar jobs.

Run `uv run python -m eval.retrieval_quality run` (needs `task up` and the
GPU, about an hour), then `report`.
"""

import argparse
import json
import statistics
import sys
import time
from pathlib import Path

import config
from eval import (
    chunk_retrieval,
    citation_check,
    format_set,
    metrics,
    progress,
    run_matching,
)
from src.knowledge import requirement_match

RESULTS = Path(__file__).parent / "results"
RUNS_PATH = RESULTS / "retrieval_quality.json"
REPORT_PATH = RESULTS / "retrieval_quality.md"
LONG = chunk_retrieval.LONG
# unit name -> (set, way of reading, characters of budget, repeats)
UNITS = {
    "format/whole": ("format", False, 0, 2),
    "format/parts": ("format", True, config.RETRIEVAL_BUDGET_CHARS, 2),
    "format/parts_half": (
        "format",
        True,
        config.RETRIEVAL_BUDGET_CHARS // 2,
        1,
    ),
    "rank/whole": ("rank", False, 0, 1),
    "rank/parts": ("rank", True, config.RETRIEVAL_BUDGET_CHARS, 1),
    "very_long/parts": ("very_long", True, config.RETRIEVAL_BUDGET_CHARS, 2),
}
VERY_LONG_JOBS = 7


def rank_items() -> list[dict]:
    """The ranking CVs of the format set in the long shapes."""
    items = []
    for index, profile in enumerate(format_set.RANK_PROFILES, start=100):
        profile = {**profile, "jobs": profile["jobs"] + chunk_retrieval.FILLER}
        texts = {
            "long standard": format_set.standard_text(profile, index),
            "long noisy": format_set.noisy_text(profile, index),
            "long mixed": format_set.mixed_text(profile, index),
        }
        for variant, text in texts.items():
            items.append(
                {
                    "id": f"K{index - 99:02d}",
                    "variant": variant,
                    "text": format_set.separated(text),
                    "grade": profile["grade"],
                }
            )
    return items


def very_long_item() -> dict:
    """One CV past the window: a profile and the filler jobs many times."""
    base = next(
        i
        for i in chunk_retrieval.hand_items()
        if i["id"] == "F01" and i["variant"] == "long standard"
    )
    profile = dict(format_set.PROFILES[0])
    jobs = profile["jobs"]
    for turn in range(VERY_LONG_JOBS):
        jobs = jobs + tuple(
            (title, f"{company} {turn + 2}", dates, bullets)
            for title, company, dates, bullets in chunk_retrieval.FILLER
        )
    text = format_set.separated(
        format_set.standard_text({**profile, "jobs": jobs}, 0)
    )
    return {
        "id": "F01",
        "variant": "very long",
        "text": text,
        "cells": base["cells"],
    }


def run_unit(name: str) -> dict:
    """Judge one set one way and keep a row for every cell or CV."""
    which, parts, budget, repeat = UNITS[name]
    if which == "format":
        items = [
            i for i in chunk_retrieval.hand_items() if i["variant"] in LONG
        ]
    elif which == "rank":
        items = rank_items()
    else:
        items = [very_long_item()]
    saved = config.RETRIEVAL_BUDGET_CHARS
    if parts:
        config.RETRIEVAL_BUDGET_CHARS = budget
    rows, cvs = [], []
    total, started, done = repeat * len(items), time.monotonic(), 0
    try:
        for turn in range(repeat):
            for item in items:
                if which == "rank":
                    requirements = format_set.rank_requirements()
                else:
                    requirements = [
                        format_set.requirement_of(c) for c in item["cells"]
                    ]
                result = requirement_match.judge_each(
                    requirements,
                    item["text"],
                    parts=True if parts else None,
                )
                done += 1
                progress.show(name, done, total, started)
                cvs.append(
                    {
                        "id": item["id"],
                        "variant": item["variant"],
                        "turn": turn,
                        "chars": len(item["text"]),
                        "calls": result.calls,
                        "prompt_tokens": result.prompt_tokens,
                        "seconds": result.seconds,
                        "in_parts": result.in_parts,
                        "grade": item.get("grade"),
                        "score": run_matching.plain_score(
                            requirements, result.judgements
                        ),
                    }
                )
                if which == "rank":
                    continue
                for cell, given in zip(
                    item["cells"], result.judgements, strict=True
                ):
                    rows.append(
                        {
                            "cell": f"{item['id']}/{item['variant']}/"
                            f"{cell['skill']}",
                            "variant": item["variant"],
                            "kind": cell["kind"],
                            "turn": turn,
                            "expected": cell["expected"],
                            "given": given.status,
                            "note": given.note,
                        }
                    )
    finally:
        config.RETRIEVAL_BUDGET_CHARS = saved
    return {"rows": rows, "cvs": cvs, "repeat": repeat, "budget": budget}


def load_runs() -> dict:
    """Read the units kept so far."""
    if RUNS_PATH.exists():
        return json.loads(RUNS_PATH.read_text(encoding="utf-8"))
    return {}


def run(again: bool) -> int:
    """Run every unit, keeping each when it ends."""
    runs = load_runs()
    for name in UNITS:
        if name in runs and not again:
            print(f"{name}: kept, skipped")
            continue
        print(f"\n{name}")
        runs[name] = run_unit(name)
        RUNS_PATH.write_text(
            json.dumps(runs, ensure_ascii=False, indent=1), encoding="utf-8"
        )
    print("\ndone")
    return 0


def right(rows: list[dict]) -> str:
    """Write the share of cells with the expected status, with its interval."""
    hits = sum(r["given"] == r["expected"] for r in rows)
    low, high = citation_check.wilson(hits, len(rows))
    return (
        f"{hits}/{len(rows)} = {hits / len(rows):.3f} ({low:.2f}-{high:.2f})"
    )


def notes_of(rows: list[dict]) -> int:
    """Count the answers that were not used as given."""
    return sum(1 for r in rows if r["note"])


def format_table(runs: dict) -> list[str]:
    """Write the accuracy of the format cells by way of reading."""
    names = ("format/whole", "format/parts", "format/parts_half")
    labels = ("whole CV", "parts", "parts, half the budget")
    lines = [
        "| Way | Cells right (Wilson) | Answers not used as given "
        "| Tokens a call | Seconds a CV | Repeats |",
        "|---|---|---:|---:|---:|---:|",
    ]
    for name, label in zip(names, labels, strict=True):
        unit = runs[name]
        cvs = unit["cvs"]
        tokens = sum(c["prompt_tokens"] for c in cvs) / sum(
            c["calls"] for c in cvs
        )
        lines.append(
            f"| {label} | {right(unit['rows'])} | {notes_of(unit['rows'])} "
            f"| {tokens:.0f} | "
            f"{statistics.mean(c['seconds'] for c in cvs):.1f} "
            f"| {unit['repeat']} |"
        )
    return lines


def by_cell(unit: dict, turn: int = 0) -> dict[str, dict]:
    """Index the rows of one repeat by cell."""
    return {r["cell"]: r for r in unit["rows"] if r["turn"] == turn}


def transitions(runs: dict) -> list[str]:
    """Write the cells whose result changed from the whole CV to parts."""
    whole = by_cell(runs["format/whole"])
    parts = by_cell(runs["format/parts"])
    lost, won = [], []
    for cell, row in whole.items():
        other = parts[cell]
        was, now = (
            row["given"] == row["expected"],
            other["given"] == other["expected"],
        )
        label = (
            f"{row['kind']}, expected {row['expected']}: "
            f"{row['given']} to {other['given']}"
        )
        if was and not now:
            lost.append(label)
        if now and not was:
            won.append(label)
    lines = [
        f"First repeat: {len(lost)} cells right whole and wrong in parts, "
        f"{len(won)} wrong whole and right in parts.",
    ]
    lines += [f"- lost: {item}" for item in lost]
    lines += [f"- won: {item}" for item in won]
    return lines


def kind_table(runs: dict) -> list[str]:
    """Write the accuracy by kind of requirement, whole and in parts."""
    kinds = ("direct", "synonym", "education", "years", "absent")
    lines = [
        "| Way | " + " | ".join(kinds) + " |",
        "|---|" + "---:|" * len(kinds),
    ]
    for name, label in (
        ("format/whole", "whole CV"),
        ("format/parts", "parts"),
    ):
        cells = []
        for kind in kinds:
            rows = [r for r in runs[name]["rows"] if r["kind"] == kind]
            hits = sum(r["given"] == r["expected"] for r in rows)
            cells.append(f"{hits}/{len(rows)}")
        lines.append(f"| {label} | " + " | ".join(cells) + " |")
    return lines


def rank_table(runs: dict) -> list[str]:
    """Write nDCG@5 of the long shapes whole and in parts."""
    lines = [
        "| Shape | nDCG@5, whole | nDCG@5, parts | Order of grades, whole "
        "| Order of grades, parts |",
        "|---|---:|---:|---|---|",
    ]
    for variant in LONG:
        cells, orders = [], []
        for name in ("rank/whole", "rank/parts"):
            part = [c for c in runs[name]["cvs"] if c["variant"] == variant]
            ranked = sorted(part, key=lambda c: -c["score"])
            grades = [c["grade"] for c in ranked]
            cells.append(f"{metrics.ndcg_at_k(grades, 5):.3f}")
            orders.append(" ".join(str(g) for g in grades))
        lines.append(
            f"| {variant} | {cells[0]} | {cells[1]} | {orders[0]} "
            f"| {orders[1]} |"
        )
    return lines


def very_long_lines(runs: dict) -> list[str]:
    """Write what happened to the CV past the window."""
    unit = runs["very_long/parts"]
    cvs = unit["cvs"]
    rows = [r for r in unit["rows"]]
    return [
        f"The CV is {cvs[0]['chars']} characters; the whole way refuses it "
        "(every status unknown, no model call).",
        f"In parts: {right(rows)} cells with the expected status, "
        f"{statistics.mean(c['seconds'] for c in cvs):.1f} s a CV, "
        f"{statistics.mean(c['calls'] for c in cvs):.0f} calls, "
        f"{cvs[0]['prompt_tokens'] // cvs[0]['calls']} tokens a call "
        f"({unit['repeat']} repeats). Given: "
        + ", ".join(f"{r['expected']} as {r['given']}" for r in rows[:5])
        + ".",
    ]


READING: list[str] = [
    "",
    "Reading (2026-12-17, dev side, one run):",
    "- The same 230 of 240 cells are right whole and in parts. Four cells "
    "moved in the first repeat, two each way, so parts neither gain nor "
    "lose on this set. The synonym group lost 4 of 48 (met read as "
    "partial) and education and absent won 2 each.",
    "- A miss never turned into unknown: the two lost cells went from met "
    "to partial, which is what a missing second line of evidence looks "
    "like.",
    "- Ranking: one of three shapes moved (long noisy, nDCG@5 0.964, two "
    "neighbours swapped); the other two are identical. One CV pair is too "
    "small to call it a loss.",
    "- Cost: a CV costs about 8 s more (14.5 s against 6.4 s) because the "
    "server holds one model and swaps to the embedding model and back. "
    "Tokens a call fall from 824 to 590.",
    "- Half the budget (600 characters) gave 0.942 on one repeat against "
    "0.958 and costs the same time, so the budget stays 1200.",
    "- A CV of 11845 characters, which the whole way refuses, gets every "
    "expected status in parts (10 of 10, two repeats, the interval is "
    "wide) in 30 s.",
    "- Limit: one run on 24 CVs; the interval of 0.93 to 0.98 does not "
    "separate the two ways, so this shows parts are not worse by more "
    "than a few points, not that they are equal.",
]


def report() -> str:
    """Write the report of the kept units."""
    runs = load_runs()
    lines = [
        "# Reading a long CV in parts",
        "",
        "The judgement reads, for each requirement, the lines of a CV that "
        "do not fit the window nearest to it (`src/knowledge/retrieval.py`). "
        "Here the same CVs that do fit are judged whole and in parts "
        "(`eval/retrieval_quality.py`), so the whole CV is the reference. "
        "Long shapes of the hand-written format set (about 2400 "
        "characters), dev side only.",
        "",
        "## Format set, long shapes",
        "",
        *format_table(runs),
        "",
        *kind_table(runs),
        "",
        *transitions(runs),
        "",
        "## Ranking, long shapes",
        "",
        *rank_table(runs),
        "",
        "## A CV past the window",
        "",
        *very_long_lines(runs),
        "",
        *READING,
        "",
    ]
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    """Run or report."""
    cli = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    cli.add_argument("command", choices=("run", "report"))
    cli.add_argument("--again", action="store_true")
    args = cli.parse_args(argv)
    if args.command == "run":
        return run(args.again)
    REPORT_PATH.write_text(report(), encoding="utf-8")
    print(f"wrote {REPORT_PATH}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
