"""Do a title prefix and a BM25 + e5 hybrid find the evidence in less text?

The judgement of a long CV reads the lines nearest each requirement until a
budget of characters is held (`src/knowledge/retrieval.py`, 1200). A smaller
budget makes a shorter prompt, so a shorter prefill. `eval/chunk_retrieval.py`
measured one retriever at a time; here the retrievers are combined and the
budgets are the two of the judgement measures, 600 and 1200 characters.

The cut is the application's, a line with the heading of its job
(`item_title`), on the long shapes of the hand-written CVs (the same files
as `eval/chunk_retrieval.py`; evidence by `eval/chunk_gold.py`, written by
the assistant, not signed by a person). Conditions:

- `e5` and `bge-m3` on `item_title`, and `e5_plain` on `item` (no heading
  with the line), which answers whether the title prefix matters at the
  budgets used now;
- `rrf`: e5 and BM25 fused by reciprocal rank, k = 60 (a chunk with no word
  of the query has no BM25 rank);
- `w25`, `w50`, `w75`: the score of e5 and of BM25, each scaled to 0..1
  over the chunks of the CV, mixed as (1 - a) * e5 + a * BM25 with a the
  weight of BM25.

Measured for each condition: the share of evidenced cells whose evidence
stands in the chunks taken for the budget (600 and 1200 characters, chunks
taken in rank order while fewer characters are held), recall at k = 1, 3
and 5, the characters held, all by kind of requirement (direct, synonym,
years, education). For a requirement with no evidence: whether BM25 and e5
together give a sign of "no evidence" that e5 alone cannot (below).

Decision rules, written before the first run (2026-12-18):
1. The hybrid stays only when, at 600 characters, one hybrid condition has
   at least 2 more evidenced cells reached than `e5` on `item_title`.
2. The budget may come down to 600 only when the best condition at 600
   reaches at least as many cells as `e5` at 1200 (the screen here), and
   then the judgement measure of `eval/retrieval_quality.py` must keep the
   accuracy of 0.958 at 600 (the rule of the task, step 5, not run here).
3. A sign of "no evidence": a cell is flagged when its best BM25 score is 0
   and its best e5 score is at most T, with T the highest value that flags
   no evidenced cell; it is of use when it flags more cells with no
   evidence than the same rule on e5 alone (best e5 score at most the
   lowest best e5 score of an evidenced cell).
If rule 1 fails the application keeps e5 or bge-m3 alone, whichever the
embedding task chose, and the result is written.

What this does not do: change the application, judge anything (no language
model is called; bge-m3 is called through the model server for its vectors,
so run it when no measure is timing the server), read Turkish CVs (BM25 here
has an English stemmer; roots of Turkish words are another experiment), or
use real CVs.

Run `task eval-hybrid-retrieval -- run` (no GPU needed; e5 on the
processor, bge-m3 through `task up`; a few minutes), then `-- report`.
"""

import argparse
import json
import statistics
import sys
import time
from pathlib import Path

from eval import chunk_gold, chunk_retrieval, chunking, progress
from eval.citation_check import wilson
from src.knowledge import bm25

RESULTS = Path(__file__).parent / "results"
RUNS_PATH = RESULTS / "hybrid_retrieval.json"
REPORT_PATH = RESULTS / "hybrid_retrieval.md"
BUDGETS = (600, 1200)
CUTOFFS = (1, 3, 5)
RRF_K = 60
WEIGHTS = {"w25": 0.25, "w50": 0.5, "w75": 0.75}
CONDITIONS = ("e5", "bge-m3", "e5_plain", "rrf", *WEIGHTS)
KINDS = ("direct", "synonym", "years", "education")
RULE_CELLS = 2


def normalized(scores: list[float]) -> list[float]:
    """Scale scores to 0..1 over the chunks; all equal gives all 0."""
    low, high = min(scores), max(scores)
    if high == low:
        return [0.0 for _ in scores]
    return [(s - low) / (high - low) for s in scores]


def order_of(scores: list[float]) -> list[int]:
    """Rank the indices by score, the earlier chunk first on a tie."""
    return sorted(range(len(scores)), key=lambda i: (-scores[i], i))


def fused_rrf(embedding: list[float], keyword: list[float]) -> list[float]:
    """Fuse two score lists by reciprocal rank (`RRF_K`).

    A chunk with a keyword score of 0 has no keyword rank and takes only the
    embedding's share.
    """
    out = [0.0] * len(embedding)
    for rank, i in enumerate(order_of(embedding), start=1):
        out[i] += 1 / (RRF_K + rank)
    found = [i for i in order_of(keyword) if keyword[i] > 0]
    for rank, i in enumerate(found, start=1):
        out[i] += 1 / (RRF_K + rank)
    return out


def weighted(
    embedding: list[float], keyword: list[float], alpha: float
) -> list[float]:
    """Mix the two scaled scores, `alpha` the weight of the keyword one."""
    a, b = normalized(embedding), normalized(keyword)
    return [(1 - alpha) * x + alpha * y for x, y in zip(a, b, strict=True)]


def taken(chunks: list[str], order: list[int], budget: int) -> list[str]:
    """Take chunks in rank order while fewer than `budget` characters."""
    out, size = [], 0
    for i in order:
        if size >= budget:
            break
        out.append(chunks[i])
        size += len(chunks[i])
    return out


def condition_scores(
    name: str, e5: list[float], bge: list[float], keyword: list[float]
) -> list[float]:
    """Give the chunk scores of one condition."""
    if name == "bge-m3":
        return bge
    if name in ("e5", "e5_plain"):
        return e5
    if name == "rrf":
        return fused_rrf(e5, keyword)
    return weighted(e5, keyword, WEIGHTS[name])


def long_items() -> list[dict]:
    """The long shapes of the hand-written CVs."""
    return [
        i
        for i in chunk_retrieval.hand_items()
        if chunk_retrieval.variant_long(i)
    ]


def run(limit: int | None) -> int:
    """Score every cell under every condition and keep one record each."""
    chunk_retrieval.check_filler()
    items = long_items()[:limit]
    five = chunk_retrieval.Scorer("e5")
    bge = chunk_retrieval.Scorer("bge-m3")
    records = []
    started, done = time.monotonic(), 0
    for item in items:
        titled = chunking.chunks_of("item_title", item["text"])
        plain = chunking.chunks_of("item", item["text"])
        for cell in item["cells"]:
            found = chunk_gold.evidence_lines(item["text"], cell, item["id"])
            query = cell["skill"]
            keyword = bm25.score(query, titled)
            scores = {
                "e5": five.scores(query, titled),
                "bge": bge.scores(query, titled),
                "plain": five.scores(query, plain),
            }
            base = {
                "id": item["id"],
                "variant": item["variant"],
                "kind": cell["kind"],
                "evidence": bool(found),
                "bm25_best": max(keyword),
                "e5_best": max(scores["e5"]),
            }
            for name in CONDITIONS:
                use = plain if name == "e5_plain" else titled
                got = condition_scores(
                    name,
                    scores["plain" if name == "e5_plain" else "e5"],
                    scores["bge"],
                    keyword if name != "e5_plain" else [0.0] * len(use),
                )
                order = order_of(got)
                record = {**base, "condition": name}
                for k in CUTOFFS:
                    record[f"hit{k}"] = chunk_gold.reached(
                        found, [use[i] for i in order[:k]]
                    )
                for budget in BUDGETS:
                    held = taken(use, order, budget)
                    record[f"hitb{budget}"] = chunk_gold.reached(found, held)
                    record[f"charsb{budget}"] = sum(len(c) for c in held)
                records.append(record)
        done += 1
        progress.show("hybrid", done, len(items), started)
    RUNS_PATH.write_text(
        json.dumps({"records": records}, separators=(",", ":")),
        encoding="utf-8",
    )
    print(f"{len(records)} records kept")
    return 0


def cells_of(records: list[dict], **want) -> list[dict]:
    """Keep the records that carry the given values."""
    return [r for r in records if all(r[k] == v for k, v in want.items())]


def reached(records: list[dict], condition: str, field: str) -> list[dict]:
    """Keep the evidenced cells of a condition that reached their evidence."""
    return [
        r
        for r in records
        if r["condition"] == condition and r["evidence"] and r[field]
    ]


def share(records: list[dict], condition: str, field: str) -> str:
    """Write hits of the evidenced cells with their Wilson interval."""
    cells = cells_of(records, condition=condition, evidence=True)
    hits = sum(r[field] for r in cells)
    low, high = wilson(hits, len(cells))
    return (
        f"{hits}/{len(cells)} = {hits / len(cells):.2f} ({low:.2f}-{high:.2f})"
    )


def count(records: list[dict], condition: str, field: str) -> int:
    """Count the evidenced cells a condition reached."""
    return len(reached(records, condition, field))


def decisions(records: list[dict]) -> list[str]:
    """Apply the three rules of the module docstring."""
    base = count(records, "e5", "hitb600")
    gains = {c: count(records, c, "hitb600") - base for c in ("rrf", *WEIGHTS)}
    best = max(gains, key=lambda c: gains[c])
    keep = gains[best] >= RULE_CELLS
    top600 = max(count(records, c, "hitb600") for c in CONDITIONS)
    at1200 = count(records, "e5", "hitb1200")
    verdict = "the hybrid stays" if keep else "the hybrid does not stay"
    screen = (
        "the screen holds, the judgement measure decides"
        if top600 >= at1200
        else "the screen fails, the budget stays 1200"
    )
    return [
        f"- Rule 1 (hybrid at 600 characters): the best hybrid is `{best}` "
        f"with {gains[best]:+d} cells over e5 ({base}); the rule needs "
        f"+{RULE_CELLS}: {verdict}.",
        f"- Rule 2 (the budget at 600): the best condition reaches {top600} "
        f"cells at 600, e5 reaches {at1200} at 1200: {screen}.",
        *absence_lines(records),
    ]


def absence_lines(records: list[dict]) -> list[str]:
    """Apply rule 3, the sign of no evidence, to the cells of e5."""
    cells = cells_of(records, condition="e5")
    found = [r for r in cells if r["evidence"]]
    absent = [r for r in cells if not r["evidence"]]
    if not found or not absent:
        return ["- Rule 3: no cells with or without evidence to compare."]
    alone = min(r["e5_best"] for r in found)
    flagged_alone = sum(r["e5_best"] <= alone for r in absent)
    lows = [r["e5_best"] for r in found if r["bm25_best"] == 0]
    both_t = min([r["e5_best"] for r in found if r["bm25_best"] == 0] or [1.0])
    flagged_both = sum(
        r["bm25_best"] == 0 and r["e5_best"] < both_t for r in absent
    )
    return [
        f"- Rule 3 (a sign of no evidence, {len(absent)} cells with none, "
        f"{len(found)} with): e5 alone flags {flagged_alone} at "
        f"{alone:.3f}; BM25 at 0 with e5 under {both_t:.3f} flags "
        f"{flagged_both} (the evidenced cells BM25 does not find: "
        f"{len(lows)}): "
        f"{'of use' if flagged_both > flagged_alone else 'no use'}.",
    ]


def table(records: list[dict]) -> list[str]:
    """Write recall and characters for each condition and budget."""
    lines = [
        "| Condition | 600 chars | chars held | 1200 chars | chars held "
        "| k=1 | k=3 | k=5 |",
        "|---|---|---:|---|---:|---|---|---|",
    ]
    for name in CONDITIONS:
        cells = cells_of(records, condition=name, evidence=True)
        lines.append(
            f"| {name} | {share(records, name, 'hitb600')} "
            f"| {statistics.mean(r['charsb600'] for r in cells):.0f} "
            f"| {share(records, name, 'hitb1200')} "
            f"| {statistics.mean(r['charsb1200'] for r in cells):.0f} "
            f"| {share(records, name, 'hit1')} "
            f"| {share(records, name, 'hit3')} "
            f"| {share(records, name, 'hit5')} |"
        )
    return lines


def kind_table(records: list[dict], field: str) -> list[str]:
    """Write the cells reached by kind of requirement for one budget."""
    lines = [
        "| Condition | " + " | ".join(KINDS) + " |",
        "|---|" + "---:|" * len(KINDS),
    ]
    for name in CONDITIONS:
        row = []
        for kind in KINDS:
            cells = cells_of(records, condition=name, evidence=True, kind=kind)
            row.append(f"{sum(r[field] for r in cells)}/{len(cells)}")
        lines.append(f"| {name} | " + " | ".join(row) + " |")
    return lines


READING: list[str] = [
    "Reading (2026-12-18, 24 long CVs, 96 cells with evidence, 24 with none):",
    "- The hybrid adds nothing. At 600 characters RRF and the three "
    "weighted mixes reach 95 of 96 cells, as e5 alone does (the rule "
    "needed 2 more), and at 1200 all of them reach 96. The hybrid does "
    "not stay.",
    "- The measure is at its ceiling: every condition but bge-m3 reaches "
    "95 or 96 of 96 at 600 characters, so it cannot tell the retrievers "
    "apart; it says the lines near a requirement are found, not which "
    "retriever is better. bge-m3 is the weakest (93 and 95), and its "
    "recall at k = 1 is 0.47 against 0.65 for e5.",
    "- The title prefix does not change what the budget reaches (e5 "
    "without it 96 of 96 at 600) but puts the evidence higher in the "
    "order (k = 1: 62 of 96 with it, 54 without; k = 3: 89 and 75), so "
    "it stays.",
    '- No sign of "no evidence": BM25 does not find 33 of the 96 '
    "cells that have evidence (synonyms, degrees), so a score of 0 from "
    "BM25 with a low e5 score flags no more cells than e5 alone (2 of "
    "24).",
    "- The budget of 600 passes this screen and is decided by the "
    "judgement measure of `eval/embed_swap.py`.",
    "- Limits: English, made-up CVs, evidence written by the assistant "
    "and not signed by a person; BM25 has an English stemmer, so Turkish "
    "endings are another experiment; one cut (`item_title`).",
]


def report() -> str:
    """Write the report of the kept run."""
    records = json.loads(RUNS_PATH.read_text(encoding="utf-8"))["records"]
    return "\n".join(
        [
            "# Title prefix and hybrid retrieval at two budgets",
            "",
            "The lines of a long CV nearest each requirement, taken for a "
            "budget of characters, by `e5`, `bge-m3`, a fusion of e5 and "
            "BM25 and a weighted mix (`eval/hybrid_retrieval.py`). The "
            "made-up English CVs of the format set in their three long "
            "shapes, evidence written by the assistant, dev side only.",
            "",
            "## Decision",
            "",
            *decisions(records),
            "",
            "## Evidence reached, by condition",
            "",
            *table(records),
            "",
            "## Cells reached by kind, 600 characters",
            "",
            *kind_table(records, "hitb600"),
            "",
            "## Cells reached by kind, 1200 characters",
            "",
            *kind_table(records, "hitb1200"),
            "",
            *READING,
            "",
        ]
    )


def main(argv: list[str] | None = None) -> int:
    """Run or report."""
    cli = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    cli.add_argument("command", choices=("run", "report"))
    cli.add_argument("--limit", type=int, default=None)
    args = cli.parse_args(argv)
    if args.command == "run":
        return run(args.limit)
    REPORT_PATH.write_text(report(), encoding="utf-8")
    print(f"wrote {REPORT_PATH}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
