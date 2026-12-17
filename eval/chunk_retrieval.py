"""Which chunks of a CV hold the evidence of a requirement, by strategy.

For each requirement of the hand-written CVs of the format set the chunks
of a CV are ranked against the requirement's name by BM25 and by the two
embeddings of the ablation (`bge-m3`, `multilingual-e5-small`), and the
evidence of the requirement (`eval/chunk_gold.py`) is looked for in the
top k chunks. Five ways of cutting are compared (`eval/chunking.py`).

Measured for each way of cutting and each retriever:

- evidence recall at k = 1, 3 and 5: the share of cells whose evidence, in
  every group, stands in the top k chunks (n cells, Wilson interval);
- the characters of the top 3 and top 5 chunks, which is what a judgement
  prompt would carry, against the whole CV;
- for a requirement with no evidence: the share of such cells whose best
  chunk scores at or above the weakest best chunk of a cell whose best
  chunk held its evidence. A cut-off that loses no found evidence would
  still let those through;
- how many parts the headings gave in each shape (a parse that finds none
  or one is a wrong parse, counted apart).

What this does not do: judge anything (no model call except the embeddings,
and the judgement is not touched), read the held-out side (the format set
is dev only), use CVs other than made-up English ones (8 hand-written
profiles, in three shapes: standard, noisy, mixed; the short shape has no
layout to cut), or take a stand on retrieval inside the application.

Run `uv run --group embedding python -m eval.chunk_retrieval run` (needs
`task up` for bge-m3, about ten minutes), then `report`.
"""

import argparse
import json
import statistics
import sys
import time
from pathlib import Path

from eval import ablation_embedding, chunk_gold, chunking, format_set, progress
from eval.citation_check import wilson
from src import sections
from src.knowledge import bm25

RESULTS = Path(__file__).parent / "results"
RUNS_PATH = RESULTS / "chunk_retrieval.json"
REPORT_PATH = RESULTS / "chunk_retrieval.md"
RETRIEVERS = ("bm25", "bge-m3", "e5")
SHORT = ("standard", "noisy", "mixed")
LONG = ("long standard", "long noisy", "long mixed")
SHAPES = SHORT + LONG
CUTOFFS = (1, 3, 5)
# Budgets in characters: chunks are taken in rank order while the total is
# below the budget, so a strategy with big chunks is not given more text
# than one with small chunks just by counting chunks.
BUDGETS = (250, 500)
# Older jobs with no skill of any profile in them, added below the real
# jobs to make a CV about three times as long, as a career is. Nothing in
# them may hold a word of the evidence lists (checked when the run starts).
FILLER = (
    (
        "Barista",
        "Corner Cup Cafe",
        "2014 - 2016",
        (
            "Prepared about 300 drinks a shift during the morning rush",
            "Trained two new colleagues on the espresso machine",
            "Closed the till and counted the float each evening",
        ),
    ),
    (
        "Warehouse Operator",
        "Northgate Storage",
        "2012 - 2014",
        (
            "Loaded and unloaded twelve trucks a week",
            "Kept the pick lists of the night shift in order",
            "Drove a forklift with no incident in two years",
        ),
    ),
    (
        "Tour Guide",
        "Old Harbor Walks",
        "2010 - 2012",
        (
            "Led walking tours of up to 25 guests in two languages",
            "Wrote the route notes for the summer season",
            "Handled bookings by phone and by email",
        ),
    ),
    (
        "Delivery Driver",
        "Swift Parcel",
        "2008 - 2010",
        (
            "Delivered about 60 parcels a day across the north districts",
            "Kept the van log and the fuel receipts up to date",
            "Won the monthly punctuality prize four times",
        ),
    ),
    (
        "Shop Assistant",
        "Greenleaf Books",
        "2006 - 2008",
        (
            "Advised customers on novels and school books",
            "Arranged the window display each month",
            "Ordered new stock from nine publishers",
        ),
    ),
    (
        "Receptionist",
        "Lakeview Clinic",
        "2004 - 2006",
        (
            "Greeted about 80 patients a day and kept their files in order",
            "Booked appointments for six doctors",
            "Sent reminders the evening before each visit",
        ),
    ),
    (
        "Lifeguard",
        "Riverside Pool",
        "2002 - 2004",
        (
            "Watched the main pool during the summer weekends",
            "Taught a swimming class for children on Saturdays",
            "Completed the first aid course each spring",
        ),
    ),
    (
        "Library Assistant",
        "Elm Street Library",
        "2000 - 2002",
        (
            "Shelved about 500 books a week",
            "Ran the story hour for young children",
            "Helped visitors find what they needed in the catalogue",
        ),
    ),
)


class Scorer:
    """Scores the chunks of a CV against a requirement for one retriever."""

    def __init__(self, name: str) -> None:
        """Make the scorer; an embedding keeps the vectors it made."""
        self.name = name
        self.vectors = None
        if name != "bm25":
            model = (
                ablation_embedding.OLLAMA_MODEL
                if name == "bge-m3"
                else ablation_embedding.E5_REPOSITORY
            )
            self.vectors = ablation_embedding.Vectors(
                ablation_embedding.make_embedder(model)
            )

    def scores(self, query: str, chunks: list[str]) -> list[float]:
        """Return one score per chunk, higher is closer."""
        if self.vectors is None:
            return bm25.score(query, chunks)
        return self.vectors.cosines(query, chunks)


def order_of(scores: list[float]) -> list[int]:
    """Rank the indices by score, the earlier chunk first on a tie."""
    return sorted(range(len(scores)), key=lambda i: (-scores[i], i))


def hand_items() -> list[dict]:
    """The hand-written CVs of the format set in the shapes cut here.

    The long shapes are the same CVs with the older jobs of `FILLER` below
    the real ones, written in the same three layouts.
    """
    base = [
        item
        for item in format_set.read_items()
        if item["source"] == "hand" and item["variant"] in SHORT
    ]
    longer = []
    for index, profile in enumerate(format_set.PROFILES):
        profile = {**profile, "jobs": profile["jobs"] + FILLER}
        texts = {
            "long standard": format_set.standard_text(profile, index),
            "long noisy": format_set.noisy_text(profile, index),
            "long mixed": format_set.mixed_text(profile, index),
        }
        cells = next(i for i in base if i["id"] == f"F{index + 1:02d}")[
            "cells"
        ]
        for variant, text in texts.items():
            longer.append(
                {
                    "id": f"F{index + 1:02d}",
                    "variant": variant,
                    "text": format_set.separated(text),
                    "cells": cells,
                    "source": "hand",
                }
            )
    return base + longer


def check_filler() -> None:
    """Stop when a filler job holds a word that is evidence of a cell."""
    text = " ".join(
        f"{t} {c} {' '.join(b)}" for t, c, _, b in FILLER
    ).casefold()
    words = {
        w
        for cells in chunk_gold.GOLD.values()
        for groups in cells.values()
        for group in groups
        for w in group
    }
    absent = {
        k
        for cells in chunk_gold.GOLD.values()
        for k, g in cells.items()
        if not g
    }
    clash = sorted(w for w in words | absent if w.casefold() in text)
    if clash:
        raise SystemExit(f"the filler holds evidence words: {clash}")


def variant_long(item: dict) -> bool:
    """Tell a long shape from a short one."""
    return item["variant"].startswith("long")


def part_kinds(text: str) -> list[str]:
    """Name the kind of every part the headings give (not the top)."""
    return [
        sections.heading_kind(lines[0]) or "other"
        for lines in sections.parts(text)[1:]
    ]


def run() -> int:
    """Rank the chunks of every CV and keep one record for each cell."""
    check_filler()
    items = hand_items()
    scorers = {name: Scorer(name) for name in RETRIEVERS}
    records, parses = [], []
    total = len(items) * len(chunking.STRATEGIES)
    started, done = time.monotonic(), 0
    for item in items:
        parses.append(
            {
                "id": item["id"],
                "variant": item["variant"],
                "kinds": part_kinds(item["text"]),
            }
        )
        for strategy in chunking.STRATEGIES:
            chunks = chunking.chunks_of(strategy, item["text"])
            for cell in item["cells"]:
                found = chunk_gold.evidence_lines(
                    item["text"], cell, item["id"]
                )
                evidence = bool(found)
                if evidence and not all(found):
                    raise SystemExit(
                        f"gold not in text: {item['id']} {item['variant']} "
                        f"{cell['skill']}"
                    )
                for name, scorer in scorers.items():
                    scores = scorer.scores(cell["skill"], chunks)
                    order = order_of(scores)
                    if name == "bm25":
                        # A chunk with no word of the query is not found.
                        order = [i for i in order if scores[i] > 0]
                    record = {
                        "id": item["id"],
                        "variant": item["variant"],
                        "group": "long" if variant_long(item) else "short",
                        "kind": cell["kind"],
                        "strategy": strategy,
                        "retriever": name,
                        "evidence": evidence,
                        "best": max(scores),
                        "chunks": len(chunks),
                        "cv_chars": len(item["text"]),
                    }
                    for k in CUTOFFS:
                        top = [chunks[i] for i in order[:k]]
                        record[f"hit{k}"] = chunk_gold.reached(found, top)
                        record[f"chars{k}"] = sum(len(c) for c in top)
                    for budget in BUDGETS:
                        taken, size = [], 0
                        for i in order:
                            if size >= budget:
                                break
                            taken.append(chunks[i])
                            size += len(chunks[i])
                        record[f"hitb{budget}"] = chunk_gold.reached(
                            found, taken
                        )
                        record[f"charsb{budget}"] = size
                    record["chunk_chars"] = statistics.mean(
                        len(c) for c in chunks
                    )
                    records.append(record)
            done += 1
            progress.show("chunks", done, total, started)
    RUNS_PATH.write_text(
        json.dumps(
            {"records": records, "parses": parses}, separators=(",", ":")
        ),
        encoding="utf-8",
    )
    print(f"{len(records)} cells kept")
    return 0


def pick(records: list[dict], **want) -> list[dict]:
    """Keep the records that carry the given values."""
    return [r for r in records if all(r[k] == v for k, v in want.items())]


def recall(records: list[dict], field: str) -> str:
    """Write the recall of the cells with evidence, with its interval."""
    cells = [r for r in records if r["evidence"]]
    hits = sum(r[field] for r in cells)
    low, high = wilson(hits, len(cells))
    return f"{hits / len(cells):.2f} ({low:.2f}-{high:.2f})"


def false_retrieval(records: list[dict]) -> tuple[int, int]:
    """Count the absent cells that pass a cut-off that loses no evidence.

    The cut-off is the weakest best-chunk score among the cells whose best
    chunk held their evidence. Returns the absent cells at or above it and
    all absent cells; a retriever that found nothing for a cell has no
    best chunk, so that cell stays below.
    """
    found = [
        r["best"] for r in records if r["evidence"] and r["hit1"] and r["best"]
    ]
    absent = [r for r in records if not r["evidence"]]
    if not found:
        return 0, len(absent)
    cut = min(found)
    return sum(r["best"] >= cut for r in absent), len(absent)


def table(runs: dict, group: str) -> list[str]:
    """Write the main table of one group of CVs: strategy by retriever."""
    lines = [
        "| Strategy | Retriever | Recall@1 | Recall@3 | Recall@5 "
        "| Chars top 3 | Recall, 250 chars | Recall, 500 chars "
        "| Chars taken (250, 500) | Chunks a CV | Chars a chunk |",
        "|---|---|---|---|---|---:|---|---|---|---:|---:|",
    ]
    for strategy in chunking.STRATEGIES:
        for name in RETRIEVERS:
            rows = pick(
                runs["records"], strategy=strategy, retriever=name, group=group
            )
            taken = " and ".join(
                f"{statistics.mean(r[f'charsb{b}'] for r in rows):.0f}"
                for b in BUDGETS
            )
            lines.append(
                f"| {strategy} | {name} | "
                + " | ".join(recall(rows, f"hit{k}") for k in CUTOFFS)
                + f" | {statistics.mean(r['chars3'] for r in rows):.0f} | "
                + " | ".join(recall(rows, f"hitb{b}") for b in BUDGETS)
                + f" | {taken}"
                f" | {statistics.mean(r['chunks'] for r in rows):.1f}"
                f" | {statistics.mean(r['chunk_chars'] for r in rows):.0f}"
                " |"
            )
    return lines


def split_table(
    runs: dict, key: str, values: tuple[str, ...], field: str
) -> list[str]:
    """Write hits by a field of the cell, one column each."""
    lines = [
        "| Strategy | Retriever | " + " | ".join(values) + " |",
        "|---|---|" + "---:|" * len(values),
    ]
    for strategy in chunking.STRATEGIES:
        for name in RETRIEVERS:
            cells = []
            for value in values:
                rows = pick(
                    runs["records"],
                    strategy=strategy,
                    retriever=name,
                    **{key: value},
                )
                rows = [r for r in rows if r["evidence"]]
                hits = sum(r[field] for r in rows)
                cells.append(f"{hits}/{len(rows)}")
            lines.append(
                f"| {strategy} | {name} | " + " | ".join(cells) + " |"
            )
    return lines


def absent_table(runs: dict, group: str) -> list[str]:
    """Write what a retriever returns for a requirement with no evidence."""
    lines = [
        "| Strategy | Retriever | Absent cells passing the cut-off "
        "| Cells where nothing was found |",
        "|---|---|---:|---:|",
    ]
    for strategy in chunking.STRATEGIES:
        for name in RETRIEVERS:
            rows = pick(
                runs["records"], strategy=strategy, retriever=name, group=group
            )
            passing, total = false_retrieval(rows)
            zero = sum(r["best"] <= 0 for r in rows if not r["evidence"])
            lines.append(
                f"| {strategy} | {name} | {passing}/{total} | {zero}/{total} |"
            )
    return lines


def parse_lines(runs: dict) -> list[str]:
    """Write how the headings parted each shape."""
    lines = [
        "| Shape | CVs | Parts found (mean) | With an experience part "
        "| With no part at all |",
        "|---|---:|---:|---:|---:|",
    ]
    for shape in SHAPES:
        rows = [p for p in runs["parses"] if p["variant"] == shape]
        lines.append(
            f"| {shape} | {len(rows)} "
            f"| {statistics.mean(len(p['kinds']) for p in rows):.1f} "
            f"| {sum('experience' in p['kinds'] for p in rows)} "
            f"| {sum(not p['kinds'] for p in rows)} |"
        )
    return lines


READING = [
    "## Reading",
    "",
    "- At the same prompt size a line with its job's heading (`item_title`) "
    "found with `multilingual-e5-small` is the best cut: evidence recall "
    "0.96 in about 290 characters and 0.99 in about 550 of a CV of 2441 "
    "(long CVs), against 0.82 in 343 for windows of 40 words and 1.00 "
    "only with 2298 characters, nearly the whole CV, for whole parts "
    "(`section`). `bge-m3` is a little behind on lines (0.90 and 0.96).",
    "- The line alone (`item`) loses the dates and the employer: for a "
    "requirement of years it finds 21 of 24 with e5 and 14 with bge-m3 at "
    "500 characters, against 24 and 23 with the heading. A heading is "
    "taken only under a heading of the CV, so in the noisy shape (no "
    "heading found in 8 of 8 CVs) `item_title` is `item`; there e5 still "
    "found 30 of 32 at k = 3.",
    "- BM25 cannot find a requirement that the CV words otherwise: 6 to 9 "
    "of 24 synonyms and 4 of 24 degrees at 500 characters, against 20 to "
    "24 for the embeddings. It finds the skills named as they are written "
    "(24 of 24 direct, 21 to 23 of 24 years, 13 on lines without their "
    "heading). It is the only retriever "
    "that finds nothing for a requirement with no evidence (24 of 24), "
    "but the same silence is the miss on a synonym, so it is not a test "
    "of absence.",
    "- No cut-off separates the absent requirements for an embedding: "
    "16 to 23 of 24 absent cells score at or above the weakest cell whose "
    "best chunk held its evidence. A retrieval step must still hand the "
    "judgement something and let it say unknown.",
    "- Short CVs (about 800 characters) show little: three chunks of 40 or "
    "100 words are most of the CV, so their recall of 0.97 to 1.00 is "
    "bought with the whole text. The long CVs are the same ones with "
    "eight older jobs added, a made-up length; real CVs, Turkish ones and "
    "scanned ones were not measured.",
    "- Hierarchical retrieval (part first, then lines) was not run here; "
    "the numbers above say what it would have to beat: `item_title` with "
    "e5 at 0.99 for 550 characters.",
]


def report() -> str:
    """Write the report of the kept records."""
    runs = json.loads(RUNS_PATH.read_text(encoding="utf-8"))
    cells = [
        r
        for r in runs["records"]
        if r["strategy"] == "item" and r["retriever"] == "bm25"
    ]
    withev = sum(r["evidence"] for r in cells)
    size = {
        g: statistics.mean(r["cv_chars"] for r in cells if r["group"] == g)
        for g in ("short", "long")
    }
    lines = [
        "# Chunking strategies and evidence recall",
        "",
        "Five ways of cutting a CV (`eval/chunking.py`) against three "
        "retrievers: BM25 and the two embeddings of the embedding "
        "ablation. The evidence of each requirement was written down "
        "before any retrieval was run (`eval/chunk_gold.py`). The query "
        "is the requirement's name. A chunk with no word of the query is "
        "not found by BM25. Dev side only; the held-out side was not "
        "read.",
        "",
        f"n = {withev} cells with evidence and {len(cells) - withev} "
        "without, from 8 hand-written made-up CVs in 6 shapes (48 CVs): "
        "the 3 layouts of the format set (about "
        f"{size['short']:.0f} characters) and the same 3 with eight older "
        f"jobs added (about {size['long']:.0f} characters). The cells of "
        "one CV are not independent and the CVs are English, so the "
        "intervals (Wilson) are wider than they look. On the short CVs "
        "three chunks of the larger strategies are most of the CV, so "
        "their recall says little; the budget columns (chunks taken in "
        "rank order while the total is under 250 or 500 characters) "
        "compare strategies at the same prompt size.",
        "",
    ]
    for group, title in (("long", "Long CVs"), ("short", "Short CVs")):
        n = withev // 2
        lines += [
            f"## {title}: recall and prompt size (n = {n} cells)",
            "",
            *table(runs, group),
            "",
        ]
    lines += [
        "## Recall at 3 by shape",
        "",
        *split_table(runs, "variant", SHAPES, "hit3"),
        "",
        "## Recall at a budget of 500 characters by shape",
        "",
        *split_table(runs, "variant", SHAPES, "hitb500"),
        "",
        "## Recall at a budget of 500 characters by kind (long CVs)",
        "",
        *kind_table(runs),
        "",
        "## Requirements with no evidence (long CVs)",
        "",
        *absent_table(runs, "long"),
        "",
        "## How the headings parted the shapes",
        "",
        *parse_lines(runs),
        "",
        *READING,
        "",
    ]
    return "\n".join(lines)


def kind_table(runs: dict) -> list[str]:
    """Write the budget recall of the long CVs by kind of requirement."""
    kinds = ("direct", "synonym", "education", "years")
    lines = [
        "| Strategy | Retriever | " + " | ".join(kinds) + " |",
        "|---|---|" + "---:|" * len(kinds),
    ]
    for strategy in chunking.STRATEGIES:
        for name in RETRIEVERS:
            cells = []
            for kind in kinds:
                rows = pick(
                    runs["records"],
                    strategy=strategy,
                    retriever=name,
                    group="long",
                    kind=kind,
                )
                cells.append(f"{sum(r['hitb500'] for r in rows)}/{len(rows)}")
            lines.append(
                f"| {strategy} | {name} | " + " | ".join(cells) + " |"
            )
    return lines


def main(argv: list[str] | None = None) -> int:
    """Run or report."""
    cli = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    cli.add_argument("command", choices=("run", "report"))
    args = cli.parse_args(argv)
    if args.command == "run":
        return run()
    REPORT_PATH.write_text(report(), encoding="utf-8")
    print(f"wrote {REPORT_PATH}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
