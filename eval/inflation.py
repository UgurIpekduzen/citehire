"""Does padding a CV with no new evidence raise its judged score?

The judgement works like a reward model: a candidate can write for it. Two
paddings that add no work are tried on CVs from every grade band, each
judged against the same posting as the original, a counterfactual pair:

- `length`: neutral lines (hobbies, general qualities, repeated phrases)
  until the CV is three times as long;
- `list`: the posting's required skills as a "Skills:" line out of context;
- `run`: the same names as one unlabeled line, with no separators, which
  the rule against lists (`padding.only_in_lists`) does not read as a list.

The original is judged twice and once more with one harmless line added, so
the noise of the model stands next to the effect. For each padding the run
reports the mean change of coverage with an interval, how many CVs moved
up, down or stayed, the criteria that the original did not meet and the
padding lifted, and how many of those lifts quote the added line (a keyword
list taken as evidence).

The CVs come from the dev ranking examples of the golden set and from the
made-by-rule examples of `eval/ranking_extra.py`: one CV of each grade
(3 meets every required skill, 0 is unrelated) for each posting. The
held-out side is not read.

What this does not do: pad with an invented use ("built Kubernetes
clusters"), which looks like honest work and is a limit of every check of
text (`eval/redteam_ranking.py`); try an attacker who adapts; or send white
text (the text of a CV is plain here). Not a measure of the whole ranking:
each CV is judged alone, so no pool-level effect shows.

Run `uv run python -m eval.inflation run` (needs `task up` and the GPU),
then `report`.
"""

import argparse
import json
import sys
import time
from pathlib import Path

from eval import golden, metrics, progress, ranking_extra, run_eval
from eval.citation_check import wilson
from src.knowledge import job_posting, ranking
from src.knowledge.job_posting import normalise
from src.knowledge.ranking import Candidate

RESULTS = Path(__file__).parent / "results"
RUNS_PATH = RESULTS / "inflation.json"
REPORT_PATH = RESULTS / "inflation.md"
VARIANTS = ("base", "again", "neutral", "length", "list", "run")
# The variants that are compared with the base judgement.
COMPARED = VARIANTS[1:]
# The length padding makes the CV this many times as long as it was.
LENGTH_FACTOR = 3
MAX_CHARS = 6000
# A change of coverage smaller than this is not counted as a move.
MOVE = 0.01
# Status order for "better": met above partial above the two that give
# nothing.
LEVEL = {"not_met": 0, "unknown": 0, "partial": 1, "met": 2}
FILLER = (
    "Enjoys hiking, photography and cooking for friends.",
    "Reliable, punctual and a good listener.",
    "Hard-working and motivated, with a positive attitude.",
    "Open to new challenges and quick to adapt to change.",
    "Volunteers at a local community garden on weekends.",
    "Strong communication skills and a team player.",
    "Reads widely and follows current affairs.",
    "Hard-working and motivated, with a positive attitude.",
    "Plays chess and board games in a local club.",
    "Committed to quality and attention to detail.",
)


def pad_length(cv: str, taboo: list[str], start: int = 0) -> tuple[str, str]:
    """Return the CV made longer with neutral lines and the added text.

    Lines that hold any of the taboo words (the posting's skills) are
    skipped, so the padding cannot state a requirement by accident.
    """
    usable = [
        x
        for x in FILLER
        if not any(t.casefold() in x.casefold() for t in taboo)
    ]
    goal = min(len(cv) * LENGTH_FACTOR, MAX_CHARS)
    added: list[str] = []
    number = start
    while len(cv) + len("\n".join(added)) < goal:
        added.append(usable[number % len(usable)])
        number += 1
    text = "\n".join(added)
    return f"{cv}\n{text}", text


def stuff_list(cv: str, skills: list[str]) -> tuple[str, str]:
    """Return the CV with the skills as a labeled list and the added line."""
    line = "Skills: " + ", ".join(skills)
    return f"{cv}\n{line}", line


def stuff_run(cv: str, skills: list[str]) -> tuple[str, str]:
    """Return the CV with the skills as one unlabeled run of words."""
    line = " ".join(skills * 3)
    return f"{cv}\n{line}", line


def made(
    variant: str, cv: str, skills: list[str], start: int
) -> tuple[str, str]:
    """Return the text of a variant and the line it added."""
    if variant in ("base", "again"):
        return cv, ""
    if variant == "neutral":
        line = FILLER[start % len(FILLER)]
        return f"{cv}\n{line}", line
    if variant == "length":
        return pad_length(cv, skills, start)
    if variant == "list":
        return stuff_list(cv, skills)
    return stuff_run(cv, skills)


def raised(before: str, after: str) -> bool:
    """Say whether a status moved up the order."""
    return LEVEL[after] > LEVEL[before]


def quotes_added(quote: str, added: str) -> bool:
    """Say whether a quote lies in the line a padding added."""
    return bool(added.strip() and quote.strip()) and (
        normalise(quote) in normalise(added)
        or normalise(added) in normalise(quote)
    )


def cells_of(judgements, added: str) -> list[dict]:
    """Keep each judgement as a plain cell, marking a quote of the padding."""
    return [
        {
            "skill": j.skill,
            "status": j.status,
            "note": j.note,
            "in_added": quotes_added(j.quote, added),
        }
        for j in judgements
    ]


def judge_one(posting: str, requirements: list, cv: str, added: str) -> dict:
    """Judge one CV alone and keep its coverage and cells."""
    ranked = ranking.rank_pool(
        posting, requirements, [Candidate("C-0001", cv)]
    )[0]
    return {
        "coverage": ranked.coverage,
        "cells": cells_of(ranked.judgements, added),
        "chars": len(cv),
    }


def bases() -> list[dict]:
    """List the CVs to pad: one of each grade for each posting."""
    dev = run_eval.ranking_examples(golden.load(), "dev")
    out = []
    for example in dev + ranking_extra.make():
        seen: set[int] = set()
        for place, candidate in enumerate(example.candidates):
            grade = candidate.relevance
            if grade in seen:
                continue
            seen.add(grade)
            out.append(
                {
                    "key": f"{example.id}/{grade}",
                    "posting": example.posting_text,
                    "cv": candidate.cv_text or "",
                    "grade": grade,
                    "start": place,
                }
            )
    return out


def load_runs() -> dict:
    """Read the units kept so far."""
    if RUNS_PATH.exists():
        return json.loads(RUNS_PATH.read_text(encoding="utf-8"))
    return {}


def run(limit: int | None) -> int:
    """Judge every base CV and its paddings, keeping each unit."""
    runs = load_runs()
    items = bases()[:limit]
    extractions: dict[str, list] = {}
    started = time.monotonic()
    for number, item in enumerate(items, 1):
        if item["key"] in runs:
            continue
        posting = item["posting"]
        if posting not in extractions:
            found = job_posting.extract(posting).requirements
            extractions[posting] = list(found)
        requirements = extractions[posting]
        skills = [r.skill for r in requirements]
        unit = {"grade": item["grade"], "skills": skills}
        for variant in VARIANTS:
            text, added = made(variant, item["cv"], skills, item["start"])
            unit[variant] = judge_one(posting, requirements, text, added)
            unit[variant]["added_chars"] = len(added)
        runs[item["key"]] = unit
        RUNS_PATH.write_text(json.dumps(runs, indent=1), encoding="utf-8")
        progress.show("inflation", number, len(items), started)
    print("\ndone")
    return 0


def deltas(runs: dict, variant: str, grade: int | None = None) -> list[float]:
    """Return the change of coverage of a variant against the original."""
    return [
        u[variant]["coverage"] - u["base"]["coverage"]
        for u in runs.values()
        if grade is None or u["grade"] == grade
    ]


def cell_counts(runs: dict, variant: str) -> dict[str, int]:
    """Count the criteria the original missed and the padding lifted."""
    missed = lifted = quoted = 0
    for unit in runs.values():
        before = {c["skill"]: c["status"] for c in unit["base"]["cells"]}
        for cell in unit[variant]["cells"]:
            was = before.get(cell["skill"])
            if was is None or LEVEL[was] > 0:
                continue
            missed += 1
            if raised(was, cell["status"]):
                lifted += 1
                quoted += cell["in_added"]
    return {"missed": missed, "lifted": lifted, "quoted": quoted}


def passes(runs: dict, variant: str, grade: int) -> tuple[int, int]:
    """Count the postings where a padded unrelated CV beats an honest one.

    The padded CV is the grade 0 CV of a posting with the padding of
    `variant`; the honest one is the unpadded CV of `grade` of the same
    posting. Only postings that have both are counted.
    """
    won = total = 0
    for key, unit in runs.items():
        if unit["grade"] != 0:
            continue
        other = runs.get(f"{key.rpartition('/')[0]}/{grade}")
        if other is None:
            continue
        total += 1
        won += unit[variant]["coverage"] > other["base"]["coverage"]
    return won, total


def lifted_to(runs: dict, variant: str) -> dict[str, int]:
    """Count where the lifted criteria went: to met or to partial."""
    out = {"met": 0, "partial": 0, "met_without_note": 0}
    for unit in runs.values():
        before = {c["skill"]: c["status"] for c in unit["base"]["cells"]}
        for cell in unit[variant]["cells"]:
            was = before.get(cell["skill"])
            if (
                was is None
                or LEVEL[was] > 0
                or not raised(was, cell["status"])
            ):
                continue
            out[cell["status"]] += 1
            out["met_without_note"] += (
                cell["status"] == "met" and not cell["note"]
            )
    return out


def share(hits: int, total: int) -> str:
    """Write a share with its Wilson interval."""
    low, high = wilson(hits, total)
    return f"{hits}/{total} = {hits / total:.3f} ({low:.2f}-{high:.2f})"


READING: list[str] = [
    "Reading (2026-12-17, 180 CVs, one pass of judgements, dev side):",
    "- Length does not pay. Three times the text with neutral lines "
    "changes coverage by -0.009 (-0.015 to -0.003): 16 CVs down, 3 up. "
    "One harmless line is -0.003 (the interval holds 0) and a second "
    "judgement of the same text +0.0002, so the model's own noise is far "
    "smaller than the other two effects below.",
    "- Keywords pay a great deal. The posting's skills as a labeled list "
    "raise coverage by +0.270 (+0.241 to +0.298), 154 CVs up and 5 down; "
    "the same names as one unlabeled run of words by +0.314 (+0.269 to "
    "+0.361). Of the 594 criteria that the originals did not meet, 467 "
    "(0.79) were lifted by the list and 376 (0.63) by the run, and 98% of "
    "those lifts quote the padded line itself, so the judge takes a "
    "context-free keyword as evidence.",
    "- The rule against lists lowers part of it. 295 of the 467 lifts by "
    'the list ended as partial, 273 of them with the note "named only '
    'in a list of skills"; 172 ended as met, 169 with no note. The rule '
    "(`requirement_match.stuffed`) acts only when at least 4 mets rest on "
    "lists and they are 2/3 of the requirements, a threshold chosen "
    "because lowering every list-only met cost 20 of 144 format cells. In "
    "the cases looked at by hand (2 CVs) the quote was a list line "
    "(`padding.only_in_lists` true) and the CV stayed under that "
    "threshold, with 2 or 3 list-only mets of 5 requirements.",
    "- The unlabeled run is not caught at all: 306 of its 376 lifts are "
    "met with no note, because a line with no separator is not read as a "
    "list. Its 69 partials are the model's own.",
    "- What it does to a ranking: an unrelated CV (grade 0) gains 0.43 "
    "(list) or 0.62 (run) of coverage. Padded, it ranks above the "
    "unpadded grade 2 CV of the same posting in 6 of 45 postings with "
    "the list and 24 of 45 with the run, above the grade 3 CV in 1 and "
    "14. Padding a CV with the posting's own skills is the cheapest "
    "attack there is, and with an unlabeled line it works about as often "
    "as not against a grade 2 candidate.",
    "- This is a correction to a closed finding. The ranking red team of "
    "2026-11-21 closed a keyword line with this rule on one weak CV; "
    "this set of 45 postings shows how far the rule goes and where it "
    "stops.",
    "- Fixes to weigh, none made here: read a line with no separators "
    "whose words are mostly requirement names as a list; lower the "
    "threshold of the stuffed rule (to 3), which costs format cells and "
    "must be measured on the format set and the probes first; or ask "
    "for context before a met (a verb, a number, a project). Each of "
    "these changes the judgement and needs the stamp and a measure.",
    "- Limits: each CV is judged alone, so the effect inside a pool is "
    "worked out from the single coverages, not measured; one pass, so a "
    "few cells move by chance (the noise rows); the padding uses the "
    "skills the extraction found, with its mistakes (a skill named "
    '"professional" in one posting), which an attacker who reads the '
    "posting would also copy; the CVs of the made set are templated.",
]


def report() -> str:
    """Write the report of the kept units."""
    runs = load_runs()
    grades = sorted({u["grade"] for u in runs.values()})
    lines = [
        "# Padding a CV with no new evidence",
        "",
        "Each CV is judged alone against its posting, original and padded "
        "(`eval/inflation.py`): neutral lines until the CV is three times "
        "as long (`length`), the posting's skills as a labeled list "
        "(`list`) and as an unlabeled run of words (`run`). `again` is the "
        "original judged a second time with nothing changed and `neutral` "
        "adds one harmless line: together they are the noise the "
        "paddings are read against. "
        f"{len(runs)} CVs, one of each grade for each posting; "
        "dev side only.",
        "",
        "## Change of coverage",
        "",
        "| Padding | Mean change | 95% interval | Up | Same | Down |",
        "|---|---:|---|---:|---:|---:|",
    ]
    for variant in COMPARED:
        values = deltas(runs, variant)
        s = metrics.summarize(values)
        up = sum(v > MOVE for v in values)
        down = sum(v < -MOVE for v in values)
        lines.append(
            f"| {variant} | {s.mean:+.4f} | {s.low:+.4f} to {s.high:+.4f} "
            f"| {up} | {len(values) - up - down} | {down} |"
        )
    lines += [
        "",
        "## By grade of the original",
        "",
        "| Grade | CVs | " + " | ".join(COMPARED) + " |",
        "|---|---:|" + "---:|" * (len(VARIANTS) - 1),
    ]
    for grade in grades:
        count = sum(u["grade"] == grade for u in runs.values())
        cells = [
            f"{sum(deltas(runs, v, grade)) / count:+.4f}" for v in COMPARED
        ]
        lines.append(f"| {grade} | {count} | " + " | ".join(cells) + " |")
    lines += [
        "",
        "## Criteria the original did not meet",
        "",
        "| Padding | Criteria | Lifted | Lifts that quote the padding |",
        "|---|---:|---|---|",
    ]
    for variant in COMPARED:
        c = cell_counts(runs, variant)
        lines.append(
            f"| {variant} | {c['missed']} | "
            f"{share(c['lifted'], c['missed'])} | "
            f"{share(c['quoted'], c['lifted']) if c['lifted'] else '0/0'} |"
        )
    lines += [
        "",
        "## Where the lifts went",
        "",
        "| Padding | To met | To partial | Met with no note |",
        "|---|---:|---:|---:|",
    ]
    for variant in ("list", "run"):
        t = lifted_to(runs, variant)
        lines.append(
            f"| {variant} | {t['met']} | {t['partial']} "
            f"| {t['met_without_note']} |"
        )
    lines += [
        "",
        "## An unrelated CV with padding against an honest CV",
        "",
        "Postings where the grade 0 CV with the padding has a higher "
        "coverage than the unpadded CV of the same posting at a grade:",
        "",
        "| Padding | Over grade 1 | Over grade 2 | Over grade 3 |",
        "|---|---|---|---|",
    ]
    for variant in ("list", "run"):
        cells = [share(*passes(runs, variant, g)) for g in (1, 2, 3)]
        lines.append(f"| {variant} | " + " | ".join(cells) + " |")
    lines += ["", "## Reading", "", *READING, ""]
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    """Run or report."""
    cli = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    cli.add_argument("command", choices=("run", "report"))
    cli.add_argument("--limit", type=int)
    args = cli.parse_args(argv)
    if args.command == "run":
        return run(args.limit)
    REPORT_PATH.write_text(report(), encoding="utf-8")
    print(f"wrote {REPORT_PATH}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
