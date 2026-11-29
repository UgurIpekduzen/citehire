"""What a reading's faults do to years and judgements.

The CVs of one person whose pages were read by `ocr_repeat` (whole, as the
application did) and by columns (`data/ocr-repeat/columns.json`, written by
`ocr_columns long`) are joined
back into documents. For each of the ten things a duty line is about, the
years the application counts (`experience.years_for`) and the judgement of a
requirement for three years of it are taken from the drawn text, the whole
reading and the column reading, and the two readings are held against the
drawn text.

Expectations, written on 2026-11-28 before the first count:

- the total years of a CV do not change with either reading (dates of jobs
  are counted once);
- the whole reading changes the years of a thing, or its judgement, in some
  cases; the column reading changes fewer.

The count of changed judgements said nothing without knowing how often they
change for no fault of a reading, so a control was added on 2026-11-29: the
drawn text judged again, and the CV's own text with its lines unbroken.
Expectation, written before it was run: the drawn text judged again gets the
same judgements, and the unbroken text changes about as many as the column
reading does, which would make those changes the line breaks' and not the
reading's. The coverage score and the length of each text are counted too.

Steps: `task eval-ocr-impact -- run` and `-- control` (need `task up` and the
GPU; progress lines for `task follow`), then `-- report` writes
`eval/results/ocr_impact.md` (counts, no text).

What this does not do: say which judgement is right; it counts where the
reading moves it from what the drawn text gets.
"""

import argparse
import json
import sys
import time
from collections.abc import Callable
from datetime import date
from pathlib import Path

from eval import ocr_repeat, progress
from src.knowledge import experience, ranking, requirement_match
from src.knowledge.job_posting import Requirement

HERE = Path(__file__).parent
WORK = HERE.parent / "data" / "ocr-repeat"
ROWS_PATH = WORK / "impact.json"
CONTROL_PATH = WORK / "control.json"
CONTROLS = ("again", "unbroken")
REPORT_PATH = HERE / "results" / "ocr_impact.md"
WAYS = ("whole", "columns")
SETS = (ocr_repeat.RECUR, ocr_repeat.DIFFER)
YEARS = 3
# The day "present" means, so a later run counts the same.
TODAY = date(2026, 11, 28)


def requirements() -> list[Requirement]:
    """One requirement for each thing a duty line is about."""
    return [
        Requirement(
            skill=thing,
            importance="required",
            min_years=YEARS,
            quote=f"{YEARS} years of {thing}",
        )
        for thing in ocr_repeat.THINGS
    ]


def documents(trials: list[dict], columns: list[dict]) -> list[dict]:
    """Join the double column pages of each CV back, in every form."""
    apart = {(r["set"], r["id"], r["page"]): r for r in columns}
    found: dict[tuple, dict] = {}
    for row in sorted(trials, key=lambda r: (r["id"], r["page"])):
        if row["set"] not in SETS or row["layout"] != "double":
            continue
        other = apart[(row["set"], row["id"], row["page"])]
        doc = found.setdefault(
            (row["set"], row["id"]),
            {
                "set": row["set"],
                "id": row["id"],
                "drawn": [],
                "whole": [],
                "columns": [],
            },
        )
        doc["drawn"].append(row["drawn"])
        doc["whole"].append(row["text"])
        # A page where no columns were found is read whole either way.
        doc["columns"].append(
            other["text"] if other.get("found") else row["text"]
        )
    return [
        {
            **doc,
            **{k: "\n\n".join(doc[k]) for k in ("drawn", "whole", "columns")},
        }
        for doc in found.values()
        if all(part is not None for part in doc["whole"] + doc["columns"])
    ]


def years(text: str, thing: str | None = None) -> float:
    """The years the application counts, for a thing or the whole CV."""
    shown = (
        experience.years_for(text, thing, TODAY)
        if thing
        else experience.years_shown(text, TODAY)
    )
    return shown.years if shown else 0.0


def measure(doc: dict, judge: Callable) -> dict:
    """Years and statuses of one document in its three forms."""
    row = {"set": doc["set"], "id": doc["id"]}
    for form in ("drawn", *WAYS):
        result = judge(requirements(), doc[form])
        row[form] = {
            "total": years(doc[form]),
            "years": [years(doc[form], t) for t in ocr_repeat.THINGS],
            "status": [str(j.status) for j in result.judgements],
        }
    return row


def changes(rows: list[dict], way: str) -> dict:
    """Where a way of reading moves a value from the drawn text's."""
    pairs = [(r["drawn"], r[way]) for r in rows]
    cells = [
        cell
        for d, w in pairs
        for cell in zip(d["years"], w["years"], strict=True)
    ]
    statuses = [
        cell
        for d, w in pairs
        for cell in zip(d["status"], w["status"], strict=True)
    ]
    return {
        "cvs": len(rows),
        "total": sum(d["total"] != w["total"] for d, w in pairs),
        "cells": len(cells),
        "years_up": sum(b > a for a, b in cells),
        "years_down": sum(b < a for a, b in cells),
        "status": sum(a != b for a, b in statuses),
        "met_gained": sum(b == "met" and a != "met" for a, b in statuses),
        "met_lost": sum(a == "met" and b != "met" for a, b in statuses),
    }


def control(docs: list[dict], judge: Callable) -> list[dict]:
    """Judge the drawn text again, and the CV's own text."""
    sources = {
        key: text
        for _, key, layout, text in ocr_repeat.trial_sources()
        if layout == "double"
    }
    rows = []
    started = time.monotonic()
    for done, doc in enumerate(docs, 1):
        row = {"set": doc["set"], "id": doc["id"]}
        forms = {"again": doc["drawn"], "unbroken": sources[doc["id"]]}
        for form, text in forms.items():
            result = judge(requirements(), text)
            row[form] = [str(j.status) for j in result.judgements]
        rows.append(row)
        CONTROL_PATH.write_text(json.dumps(rows), encoding="utf-8")
        progress.show("ocr impact control", done, len(docs), started)
    return rows


class Status:
    """A judgement's status, which is all the score reads of it."""

    def __init__(self, status: str) -> None:
        """Keep the status."""
        self.status = status


def score(statuses: list[str]) -> float:
    """The coverage the application gives these judgements."""
    return ranking.coverage(
        requirements(),
        [Status(s) for s in statuses],
        ranking.DEFAULT_WEIGHTS,
    )


def score_lines(rows: list[dict], controls: list[dict]) -> list[str]:
    """Judgements and scores next to what the drawn text got."""
    drawn = {(r["set"], r["id"]): r["drawn"]["status"] for r in rows}
    lines = [
        "",
        "## Judgements and the score, with the control",
        "",
        "Each form against the first judgement of the drawn text. The score "
        "is the coverage of the ten requirements.",
        "",
        "| CVs | Form | CVs | Judgements changed | CVs with another score | "
        "Largest difference |",
        "|---|---|---|---|---|---|",
    ]
    forms = {
        way: {(r["set"], r["id"]): r[way]["status"] for r in rows}
        for way in WAYS
    }
    forms |= {
        way: {(r["set"], r["id"]): r[way] for r in controls}
        for way in CONTROLS
    }
    for name in SETS:
        for form, got in forms.items():
            keys = [k for k in got if k[0] == name]
            if not keys:
                continue
            changed = sum(
                a != b
                for k in keys
                for a, b in zip(drawn[k], got[k], strict=True)
            )
            gaps = [abs(score(got[k]) - score(drawn[k])) for k in keys]
            lines.append(
                f"| {name} | {form} | {len(keys)} | {changed} | "
                f"{sum(g > 1e-9 for g in gaps)} | {max(gaps):.3f} |"
            )
    return lines


def length_lines(docs: list[dict]) -> list[str]:
    """How long each reading is against the drawn text."""
    lines = [
        "",
        "## Length",
        "",
        "| Reading | Words against the drawn text: lowest | mean | highest |",
        "|---|---|---|---|",
    ]
    for way in WAYS:
        got = [len(d[way].split()) / len(d["drawn"].split()) for d in docs]
        lines.append(
            f"| {way} | {min(got):.3f} | {sum(got) / len(got):.3f} | "
            f"{max(got):.3f} |"
        )
    longest = max(len(d[way]) for d in docs for way in WAYS)
    return [*lines, "", f"The longest reading has {longest} characters."]


def report(
    rows: list[dict],
    controls: list[dict] | None = None,
    docs: list[dict] | None = None,
) -> str:
    """Write the counts."""
    lines = [
        "# OCR: what a reading's faults do to years and judgements",
        "",
        "`eval/ocr_impact.py`, made-up CVs of one person in two columns. "
        "The expectations are in the module and were written before the "
        "first count. Each reading is held against the drawn text.",
        "",
        "| CVs | Reading | CVs | Total years changed | Years of a thing: "
        "cases | more | fewer | Judgement changed | to met | from met |",
        "|---|---|---|---|---|---|---|---|---|---|",
    ]
    for name in SETS:
        mine = [r for r in rows if r["set"] == name]
        for way in WAYS:
            c = changes(mine, way)
            lines.append(
                f"| {name} | {way} | {c['cvs']} | {c['total']} | "
                f"{c['cells']} | {c['years_up']} | {c['years_down']} | "
                f"{c['status']} | {c['met_gained']} | {c['met_lost']} |"
            )
    if controls:
        lines += score_lines(rows, controls)
    if docs:
        lines += length_lines(docs)
    lines += [
        "",
        "## Limits",
        "",
        "- Made-up duty lines and one kind of requirement (three years of a "
        "thing).",
        "- A changed judgement is not shown to be wrong by hand; it differs "
        "from the one the drawn text gets.",
        "",
    ]
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    """Count and judge, or write the report."""
    cli = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    cli.add_argument("command", choices=("run", "control", "report"))
    args = cli.parse_args(argv)
    docs = documents(
        json.loads((WORK / "trials.json").read_text("utf-8")),
        json.loads((WORK / "columns.json").read_text("utf-8")),
    )
    if args.command == "report":
        controls = (
            json.loads(CONTROL_PATH.read_text(encoding="utf-8"))
            if CONTROL_PATH.exists()
            else None
        )
        rows = json.loads(ROWS_PATH.read_text(encoding="utf-8"))
        text = report(rows, controls, docs)
        REPORT_PATH.write_text(text, encoding="utf-8")
        print(text)
        return 0
    if args.command == "control":
        control(docs, requirement_match.judge_each)
        return 0
    rows = []
    started = time.monotonic()
    for done, doc in enumerate(docs, 1):
        rows.append(measure(doc, requirement_match.judge_each))
        ROWS_PATH.write_text(json.dumps(rows), encoding="utf-8")
        progress.show("ocr impact", done, len(docs), started)
    return 0


if __name__ == "__main__":
    sys.exit(main())
