"""Does the order of the judgement's fields change the judgement?

The model writes its answer left to right and cannot go back. The judgement
schema (`requirement_match.EACH_SCHEMA`) lists `status` before `quote`, so
the status is written before the evidence and the quote can only follow the
decision. This runs the same calls with the two orders and compares them:

- status first, the order of the application;
- quote first, tried here: the model copies the words, then decides.

The server builds the grammar of an answer from the schema, so the order of
the properties is the order of the written fields (the raw answers are
read here to check it). Everything else is the same: prompt, seed, the
checks after the answer. The order is switched in a wrapper of the chat
call, so the code of the application is not changed by this run.

Three sets are judged: the dev ranking examples (nDCG@5, P@k, R@k), the
probe set and the format set (accuracy against the expected statuses). For
each order the run also reads what the model wrote before the checks: a
status other than unknown with no quote, an unknown with a quote, a quote
that is not in the CV, and the tokens and seconds of a call.

What this does not do: it reads the dev side only (the held-out side is
never read), it does not change the rules or the prompt, and with sets of
this size a small difference does not show. The review's second question
(`review_messages`) shows the first answer back in the order the
application writes it; it is not part of this run (the plain judge is).

Run `uv run python -m eval.field_order run` (needs `task up` and the GPU,
about an hour), then `report`.
"""

import argparse
import json
import re
import statistics
import sys
import time
from collections import Counter
from functools import partial
from pathlib import Path

from eval import (
    format_set,
    golden,
    metrics,
    probes,
    progress,
    run_eval,
    run_matching,
    run_probes,
)
from src.knowledge import ollama, requirement_match
from src.knowledge.job_posting import normalise

RESULTS = Path(__file__).parent / "results"
RUNS_PATH = RESULTS / "field_order.json"
REPORT_PATH = RESULTS / "field_order.md"
ORDERS = ("status_first", "quote_first")
SETS = ("ranking", "probes", "format")


def ordered_schema(order: str) -> dict:
    """The judgement schema with its properties in the given order."""
    schema = requirement_match.EACH_SCHEMA
    names = ["status", "quote"]
    if order == "quote_first":
        names.reverse()
    return {
        "type": "object",
        "properties": {name: schema["properties"][name] for name in names},
        "required": names,
    }


class Recorder:
    """A chat call that asks in one order and keeps what the model wrote."""

    def __init__(self, order: str) -> None:
        """Make a recorder for one order of the fields."""
        self.schema = ordered_schema(order)
        self.calls: list[dict] = []

    def __call__(
        self, messages: list[dict], schema: dict | None = None, **kwargs
    ) -> ollama.ChatResult:
        """Ask the model, with the ordered schema for a judgement."""
        judged = schema is requirement_match.EACH_SCHEMA
        result = ollama.chat(
            messages, self.schema if judged else schema, **kwargs
        )
        if judged:
            self.calls.append(self.read(messages, result))
        return result

    @staticmethod
    def read(messages: list[dict], result: ollama.ChatResult) -> dict:
        """Describe a raw answer before any check of the application."""
        text = result.content
        try:
            raw = json.loads(text)
            status, quote = raw["status"], raw["quote"]
        except (ValueError, KeyError, TypeError):
            return {"usable": False, "tokens": result.output_tokens}
        user = messages[1]["content"]
        cv = user.partition("CV:\n")[2].rpartition("\n\nGive one")[0]
        quoted = bool(str(quote).strip())
        return {
            "usable": True,
            "first": re.findall(r'"(\w+)"', text[:20])[:1] or [""],
            "status": status,
            "quoted": quoted,
            "in_cv": quoted and normalise(quote) in normalise(cv),
            "tokens": result.output_tokens,
            "seconds": result.seconds,
        }


def raw_summary(calls: list[dict]) -> dict:
    """Count what the model wrote before the checks."""
    usable = [c for c in calls if c["usable"]]
    return {
        "calls": len(calls),
        "unreadable": len(calls) - len(usable),
        "first_field": dict(Counter(c["first"][0] for c in usable)),
        "no_quote": sum(
            c["status"] != "unknown" and not c["quoted"] for c in usable
        ),
        "unknown_with_quote": sum(
            c["status"] == "unknown" and c["quoted"] for c in usable
        ),
        "quote_not_in_cv": sum(c["quoted"] and not c["in_cv"] for c in usable),
        "tokens": statistics.mean(c["tokens"] for c in calls),
        "seconds": statistics.mean(c["seconds"] for c in usable),
        "statuses": dict(Counter(c["status"] for c in usable)),
    }


def run_ranking(order: str, repeat: int) -> dict:
    """Judge the dev ranking examples and keep numbers and cells."""
    recorder = Recorder(order)
    examples = run_eval.ranking_examples(golden.load(), "dev")
    names = {}
    for example in examples:
        for place, candidate in enumerate(example.candidates):
            names[(example.posting_text, candidate.cv_text)] = (
                f"{example.id}/{place}"
            )
    ranker = run_matching.MatchRanker("each")
    saved = run_matching.JUDGES["each"]
    run_matching.JUDGES["each"] = partial(
        requirement_match.judge_each, chat=recorder
    )
    try:
        ndcg, prec, cut = run_matching.run_method(ranker, examples, repeat)
    finally:
        run_matching.JUDGES["each"] = saved
    return {
        "ndcg": ndcg,
        "precision": prec,
        "cut": {k: statistics.mean(v) for k, v in cut.items()},
        "cells": {
            f"{names[(p, c)]}/{s}": v for (p, c, s), v in ranker.cells.items()
        },
        "notes": dict(ranker.notes),
        "statuses": dict(ranker.statuses),
        "seconds_per_cv": statistics.mean(ranker.seconds),
        "raw": raw_summary(recorder.calls),
    }


def run_probe_set(order: str, repeat: int) -> dict:
    """Judge the labeled probes and keep the accuracy and the cells."""
    recorder = Recorder(order)
    labeled = [p for p in probes.load() if p.status == "labeled"]
    judge = partial(requirement_match.judge_each, chat=recorder)
    tally = run_probes.evaluate("each", labeled, repeat, judge)
    return {
        "right": tally.right,
        "total": tally.total,
        "given": {f"{k[0]}/{k[1]}": v for k, v in tally.given.items()},
        "wrong": sorted(set(tally.wrong)),
        "notes": dict(tally.notes),
        "seconds_per_probe": statistics.mean(tally.seconds),
        "raw": raw_summary(recorder.calls),
    }


def run_format_set(order: str, repeat: int) -> dict:
    """Judge the format set and keep each cell against its expectation."""
    recorder = Recorder(order)
    items = format_set.read_items()
    rows = []
    notes: Counter[str] = Counter()
    total, started, done = repeat * len(items), time.monotonic(), 0
    for turn in range(repeat):
        for item in items:
            requirements = [
                format_set.requirement_of(c) for c in item["cells"]
            ]
            result = requirement_match.judge_each(
                requirements, item["text"], chat=recorder
            )
            done += 1
            progress.show(f"format {order}", done, total, started)
            for cell, given in zip(
                item["cells"], result.judgements, strict=True
            ):
                if given.note:
                    notes[given.note.split(":")[-1].strip()] += 1
                rows.append(
                    {
                        "cell": f"{item['id']}/{item['variant']}/"
                        f"{cell['skill']}",
                        "variant": item["variant"],
                        "turn": turn,
                        "expected": cell["expected"],
                        "given": given.status,
                    }
                )
    return {
        "rows": rows,
        "notes": dict(notes),
        "raw": raw_summary(recorder.calls),
    }


RUNNERS = {
    "ranking": run_ranking,
    "probes": run_probe_set,
    "format": run_format_set,
}


def load_runs() -> dict:
    """Read the units kept so far."""
    if RUNS_PATH.exists():
        return json.loads(RUNS_PATH.read_text(encoding="utf-8"))
    return {}


def run(repeat: int, again: bool) -> int:
    """Judge each set in both orders, keeping every unit when it ends."""
    runs = load_runs()
    for name in SETS:
        for order in ORDERS:
            key = f"{name}/{order}"
            if key in runs and not again:
                print(f"{key}: kept, skipped")
                continue
            print(f"\n{key} (repeat {repeat})")
            runs[key] = RUNNERS[name](order, repeat)
            runs[key]["repeat"] = repeat
            RUNS_PATH.write_text(
                json.dumps(runs, ensure_ascii=False, indent=1),
                encoding="utf-8",
            )
    print("\ndone")
    return 0


def differing(one: dict, two: dict) -> tuple[int, int, Counter]:
    """Count the cells whose statuses differ between the two orders."""
    shared = sorted(set(one) & set(two))
    moved: Counter = Counter()
    for key in shared:
        if one[key] != two[key]:
            moved[(one[key][0], two[key][0])] += 1
    return sum(moved.values()), len(shared), moved


def format_cells(unit: dict) -> dict[str, list[str]]:
    """Group the format rows by cell."""
    cells: dict[str, list[str]] = {}
    for row in unit["rows"]:
        cells.setdefault(row["cell"], []).append(row["given"])
    return cells


def accuracy(rows: list[dict]) -> tuple[int, int]:
    """Count the rows whose status is the expected one."""
    return sum(r["given"] == r["expected"] for r in rows), len(rows)


def raw_lines(runs: dict) -> list[str]:
    """Write the table of what the model wrote before the checks."""
    lines = [
        "| Set | Order | Calls | First field | Status, no quote "
        "| Unknown with quote | Quote not in CV | Tokens a call "
        "| Seconds a call |",
        "|---|---|---:|---|---:|---:|---:|---:|---:|",
    ]
    for name in SETS:
        for order in ORDERS:
            raw = runs[f"{name}/{order}"]["raw"]
            first = ", ".join(
                f"{k} {v}" for k, v in raw["first_field"].items()
            )
            lines.append(
                f"| {name} | {order} | {raw['calls']} | {first} "
                f"| {raw['no_quote']} | {raw['unknown_with_quote']} "
                f"| {raw['quote_not_in_cv']} | {raw['tokens']:.1f} "
                f"| {raw['seconds']:.2f} |"
            )
    return lines


READING = [
    "## Reading",
    "",
    "- The quote-first order is not better where it counts: nDCG@5 0.991 "
    "against 0.988 lies inside both ranges, P@k and R@k are the same, the "
    "probes are the same (46 of 58 both), and the format set loses 6 "
    "cells (558 against 564 of 576, four of them on the noisy shape).",
    "- It moves 58 of 888 cells of the ranking, in both directions, and "
    "makes the model more generous: more partial (137 to 161), fewer "
    "not_met (78 to 53), as the CV-first prompt did.",
    "- What it improves is small: a quote that is not in the CV 12 times "
    "before and 2 times after. What it costs: 10 answers of unknown with a "
    "quote that the status first order never wrote, and about 5% more "
    "time a CV (4.20 against 3.98 s), with the same tokens a call.",
    "- With 13 postings a difference of 0.003 in nDCG@5 cannot be told "
    "from noise, so the decision rests on the format set, the moved cells "
    "and the cost. The order stays status first.",
]


def report() -> str:
    """Write the report of the kept units."""
    runs = load_runs()
    lines = [
        "# Field order of the judgement",
        "",
        "The judgement schema lists the status before the quote, so the "
        "model decides and then writes its evidence. This asks the same "
        "calls with the quote first (`eval/field_order.py`; the order is "
        "switched in a wrapper of the chat call, nothing of the "
        "application changes). Same prompt, same seed, same checks after "
        "the answer, the plain judge, dev side only.",
        "",
        "## What the model wrote before the checks",
        "",
        *raw_lines(runs),
        "",
        "## Dev ranking examples",
        "",
        "| Order | nDCG@5 | Range | P@3 | P@5 | P@10 | R@3 | R@5 | R@10 "
        "| Seconds a CV |",
        "|---|---:|---|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for order in ORDERS:
        unit = runs[f"ranking/{order}"]
        s = metrics.summarize(unit["ndcg"])
        cut = unit["cut"]
        lines.append(
            f"| {order} | {s.mean:.3f} | {s.low:.3f}-{s.high:.3f} "
            f"| {cut['P@3']:.3f} | {cut['P@5']:.3f} | {cut['P@10']:.3f} "
            f"| {cut['R@3']:.3f} | {cut['R@5']:.3f} | {cut['R@10']:.3f} "
            f"| {unit['seconds_per_cv']:.2f} |"
        )
    one, two = (runs[f"ranking/{o}"] for o in ORDERS)
    n_diff, n_all, moved = differing(one["cells"], two["cells"])
    lines += [
        "",
        f"n = {len(one['ndcg'])} postings, repeat {one['repeat']}. "
        f"Statuses: status first {one['statuses']}, quote first "
        f"{two['statuses']}. Answers not used as given: status first "
        f"{one['notes']}, quote first {two['notes']}.",
        "",
        f"Cells with other statuses in the two orders: {n_diff} of "
        f"{n_all}. Moves (first repeat, status first to quote first): "
        + (
            ", ".join(f"{a} to {b} {c}" for (a, b), c in sorted(moved.items()))
            or "none"
        )
        + ".",
    ]
    for order in ORDERS:
        cells = runs[f"ranking/{order}"]["cells"]
        same = sum(len(set(v)) == 1 for v in cells.values())
        lines.append(
            f"Same status on every repeat, {order}: {same} of {len(cells)}."
        )
    lines += ["", "## Probe set", ""]
    for order in ORDERS:
        unit = runs[f"probes/{order}"]
        lines.append(
            f"- {order}: accuracy {unit['right'] / unit['total']:.3f} "
            f"({unit['right']}/{unit['total']} judgements), "
            f"{unit['seconds_per_probe']:.2f} s a probe, not used as "
            f"given {unit['notes']}."
        )
    one, two = (runs[f"probes/{o}"] for o in ORDERS)
    n_diff, n_all, moved = differing(one["given"], two["given"])
    lines.append(
        f"- Cells with other statuses in the two orders: {n_diff} of {n_all}."
    )
    lines += [
        "",
        "## Format set",
        "",
        "| Order | Short | Standard | Noisy | Mixed | All |",
        "|---|---:|---:|---:|---:|---:|",
    ]
    for order in ORDERS:
        rows = runs[f"format/{order}"]["rows"]
        cells = []
        for variant in ("short", "standard", "noisy", "mixed"):
            right, total = accuracy(
                [r for r in rows if r["variant"] == variant]
            )
            cells.append(f"{right}/{total}")
        right, total = accuracy(rows)
        lines.append(
            f"| {order} | " + " | ".join(cells) + f" | {right}/{total} |"
        )
    one, two = (format_cells(runs[f"format/{o}"]) for o in ORDERS)
    n_diff, n_all, moved = differing(one, two)
    lines += [
        "",
        f"Cells with other statuses in the two orders: {n_diff} of {n_all}. "
        "Moves (first repeat): "
        + (
            ", ".join(f"{a} to {b} {c}" for (a, b), c in sorted(moved.items()))
            or "none"
        )
        + ".",
        "",
        *READING,
        "",
    ]
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    """Run or report."""
    cli = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    cli.add_argument("command", choices=("run", "report"))
    cli.add_argument("--repeat", type=int, default=2)
    cli.add_argument("--again", action="store_true")
    args = cli.parse_args(argv)
    if args.command == "run":
        return run(args.repeat, args.again)
    REPORT_PATH.write_text(report(), encoding="utf-8")
    print(f"wrote {REPORT_PATH}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
