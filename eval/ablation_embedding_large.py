"""The embedding ablation again, on a larger dev set.

The first ablation (`eval/ablation_embedding.py`, 13 dev ranking postings)
found coverage plus a quarter of an embedding's cosine at 0.993 to 0.994
of nDCG@5 against 0.979 for coverage alone: a direction, but 0.014 under
the margin of 0.02 and with overlapping intervals. This run asks whether
the gain is real with more postings.

The set is the 13 dev postings of the golden set plus 32 made by rule
(`eval/ranking_extra.py`, grades known by construction, English, not signed
by a person), 45 in all. The held-out side is not read.

Fixed before the first run (2026-12-17), the same as the first ablation:
the rankers, the 100 shuffles of each pool, the margin of 0.02 of nDCG@5
and the two conditions (the embedding beats BM25 alone or fused, and
coverage plus a share of it beats coverage alone). The decision is taken on
all 45 postings. The 32 new ones are reported on their own as a check that
the 13 old ones do not carry the result, and the 13 for continuity.

What this does not do: it does not test Turkish (the set is English), does
not use real CVs, and the new CVs are templated, so their wording is more
regular than a person's. The coverage of the 13 old postings is taken from
the first run (`ablation_embedding_coverage.json`) and not judged again.

Run `uv run --group embedding python -m eval.ablation_embedding_large run`
(needs `task up` and the model `bge-m3` in Ollama), then `report`.
"""

import argparse
import json
import shutil
import statistics
import sys
from pathlib import Path

from eval import ablation_embedding as base
from eval import golden, metrics, ranking_extra, run_eval

RESULTS = Path(__file__).parent / "results"
RUNS_PATH = RESULTS / "ablation_embedding_large.json"
REPORT_PATH = RESULTS / "ablation_embedding_large.md"
COVERAGE_PATH = RESULTS / "ablation_embedding_large_coverage.json"


def all_examples() -> list[golden.RankingExample]:
    """Return the dev postings of the golden set and the extra ones."""
    dev = run_eval.ranking_examples(golden.load(), "dev")
    return dev + ranking_extra.make()


def coverage_for(examples: list[golden.RankingExample]) -> dict[str, float]:
    """Return the coverage of every pair, judging only the missing ones."""
    if not COVERAGE_PATH.exists():
        shutil.copy(base.COVERAGE_PATH, COVERAGE_PATH)
    table = json.loads(COVERAGE_PATH.read_text(encoding="utf-8"))
    missing = [
        e
        for e in examples
        if any(
            base.key_of(e.posting_text, c.cv_text or "") not in table
            for c in e.candidates
        )
    ]
    print(f"{len(missing)} postings to judge of {len(examples)}")
    for number, example in enumerate(missing, 1):
        table.update(base.coverage_table([example]))
        COVERAGE_PATH.write_text(json.dumps(table) + "\n", encoding="utf-8")
        print(f"coverage {number}/{len(missing)}", flush=True)
    return table


def run_all() -> int:
    """Embed, score every setting on every posting and keep the results."""
    examples = all_examples()
    print(f"{len(examples)} postings, {base.SHUFFLES} shuffles", flush=True)
    table = coverage_for(examples)
    vectors = {m: base.Vectors(base.make_embedder(m)) for m in base.MODELS}
    results = {}
    for setting in base.settings():
        ranker = base.build_ranker(setting, vectors, table)
        measured = base.per_posting(ranker, examples)
        values = measured["ndcg"]
        results[setting.name] = {
            "values": values,
            "mean": statistics.mean(values.values()),
            "at_k": {k: v for k, v in measured.items() if k != "ndcg"},
        }
        print(
            f"{setting.name}: {results[setting.name]['mean']:.3f}", flush=True
        )
    record = {
        "shuffles": base.SHUFFLES,
        "settings": results,
        "embedding": {
            m: {"seconds": v.seconds, "texts": v.texts}
            for m, v in vectors.items()
        },
        "sizes": {e.id: len(e.candidates) for e in examples},
        "relevant": {
            e.id: sum(
                c.relevance >= metrics.RELEVANT_GRADE for c in e.candidates
            )
            for e in examples
        },
    }
    RUNS_PATH.write_text(json.dumps(record, indent=1) + "\n", "utf-8")
    return 0


def subset(record: dict, keep: set[str]) -> dict:
    """Return the record cut to the postings in `keep`, means redone."""
    settings = {}
    for name, row in record["settings"].items():
        values = {k: v for k, v in row["values"].items() if k in keep}
        settings[name] = {
            "values": values,
            "mean": statistics.mean(values.values()),
            "at_k": {
                m: {k: v for k, v in found.items() if k in keep}
                for m, found in row["at_k"].items()
            },
        }
    ids = [i for i in record["sizes"] if i in keep]
    return {
        "settings": settings,
        "pool_sizes": [record["sizes"][i] for i in ids],
        "relevant": [record["relevant"][i] for i in ids],
    }


def view(title: str, part: dict) -> list[str]:
    """Write the table and the verdict of one set of postings."""
    found = part["settings"]
    plain, plain_values = (
        found["coverage"]["mean"],
        found["coverage"]["values"],
    )
    bm25_values = found["BM25"]["values"]
    lines = [
        f"## {title}",
        "",
        "| Ranker | nDCG@5 | Against BM25 | Against coverage |",
        "|---|---|---|---|",
    ]
    for name, row in found.items():
        against_bm25 = (
            "" if name == "BM25" else base.wins(row["values"], bm25_values)
        )
        against_plain = (
            ""
            if name == "coverage"
            else base.wins(row["values"], plain_values)
        )
        lines.append(
            f"| {name} | {base.summary_of(row['values'])} | "
            f"{against_bm25} | {against_plain} |"
        )
    lines += ["", f"Coverage alone is {plain:.3f}.", ""]
    for model, verdict in base.decision(part).items():
        lines.append(
            f"- {model}: beats BM25 {verdict['beats_bm25']}, beats coverage "
            f"{verdict['beats_coverage']}, "
            f"**{'stays' if verdict['stays'] else 'falls'}**."
        )
    return lines


READING: list[str] = [
    "Reading (2026-12-17, one run, coverage from one pass of judgements):",
    "- The gain of the first ablation did not hold. On all 45 postings "
    "coverage is 0.954 and coverage plus a quarter of bge-m3 is 0.959 "
    "(+0.005), plus a quarter of e5 0.957 (+0.003). Both are under the "
    "margin of 0.02, the intervals overlap almost completely and the "
    "postings split 18 better, 17 same, 10 worse. Both embeddings fall by "
    "the rule fixed in advance.",
    "- On the 32 made postings alone the gain is +0.001 (0.944 to 0.945), "
    "so the +0.015 on the 13 golden postings was the small set. Coverage "
    "is not at its ceiling there (0.944), so room was left for the "
    "embedding to help and it did not.",
    "- The embeddings are still a better similarity than BM25 beside "
    "fusion (0.864 and 0.854 alone against 0.821 on all postings), but "
    "alone they stay far behind coverage (0.864 against 0.954) and RRF "
    "adds nothing over the embedding alone (0.865 and 0.846).",
    "- Mixing BM25 into coverage stays worse than coverage alone (0.938 "
    "at a quarter, 0.910 at a half).",
    "- Precision and recall at k say the same: coverage plus an embedding "
    "ties coverage at k=5 and k=10, and at k=3 the best row is 0.970 "
    "against 0.959, inside the intervals. At k=10 the pool is not larger "
    "than 10 in 37 of 45 postings, so those columns carry no information.",
    "- Decision: the embedding does not join the coverage score. It "
    "failed at n=45 (and at n=32 made postings), not only at n=13.",
    "- Limits: English text only, so the multilingual strength of both "
    "models is not tested; the 32 new CVs are templated (an alias in 30% "
    "of mentions), more regular than a person's; their grades come from "
    "the rule that made them, not from a person; one pass of judgements.",
]


def report() -> str:
    """Write the report from the saved measurement and return its text."""
    record = json.loads(RUNS_PATH.read_text(encoding="utf-8"))
    ids = list(record["sizes"])
    new = {i for i in ids if i.startswith("extra-")}
    old = set(ids) - new
    lines = [
        "# The embedding ablation on a larger dev set",
        "",
        f"{len(ids)} dev ranking postings: {len(old)} of the golden set and "
        f"{len(new)} made by rule (`eval/ranking_extra.py`), "
        f"{record['shuffles']} shuffles of each pool. The held-out side was "
        "not read. nDCG@5 is averaged over the shuffles of a posting, then "
        "over the postings. The decision is taken on all postings, by the "
        f"rule of the first ablation (margin {base.MARGIN}), fixed before "
        "the run. Command: `uv run --group embedding python -m "
        "eval.ablation_embedding_large run`.",
        "",
    ]
    for title, keep in (
        ("All postings (the decision)", set(ids)),
        ("The made postings alone (a check)", new),
        ("The golden postings alone (the first ablation)", old),
    ):
        lines += view(f"{title}, n={len(keep)}", subset(record, keep)) + [""]
    lines += base.cutoff_tables(subset(record, set(ids)))
    lines += ["", "## Reading", "", *READING, ""]
    text = "\n".join(lines)
    REPORT_PATH.write_text(text, encoding="utf-8")
    return text


def main(argv: list[str] | None = None) -> int:
    """Run the measurement (`run`) or write the report (`report`)."""
    cli = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    cli.add_argument("command", choices=("run", "report"))
    args = cli.parse_args(argv)
    if args.command == "run":
        return run_all()
    print(report())
    return 0


if __name__ == "__main__":
    sys.exit(main())
