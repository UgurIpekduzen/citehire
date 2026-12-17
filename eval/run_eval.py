"""Run a ranker on the golden set's ranking examples and report the metrics.

A ranker is a function from the posting text and the CV texts to one
score per CV. The evaluation hands the candidates over in a shuffled
order: the golden set lists them best first, so a ranker that keeps the
order it is given would otherwise look perfect. The shuffle is fixed by a
seed, so a run can be repeated exactly.

Rules that protect the result:

- Only labeled ranking examples count.
- The dev side is the default. The held-out side needs `--final`, which
  is meant for the one report at the end of a milestone, never for
  tuning (CLAUDE.md, Evaluation).
- Candidates that are references to a dataset row are not resolved here;
  the golden set has none yet and the run stops if one appears.

Run `uv run python -m eval.run_eval --ranker bm25 --repeat 20`; `--ranker
random` gives the floor.
"""

import argparse
import random
import sys
from collections.abc import Callable
from dataclasses import dataclass
from functools import partial

from eval import golden, metrics
from src.knowledge import bm25

K = 5
# The cut-offs of precision and recall (nDCG stays at K).
CUTOFFS = (3, 5, 10)

# A ranker: (posting text, CV texts) -> one score per CV, higher is better.
Ranker = Callable[[str, list[str]], list[float]]


@dataclass(frozen=True)
class ExampleResult:
    """The metrics of one ranking example."""

    example_id: str
    ndcg: float
    precision: float
    precision_at: dict[int, float]
    recall_at: dict[int, float]


def random_ranker(seed: int, posting: str, cvs: list[str]) -> list[float]:
    """Score every CV with a random number: the floor to beat."""
    rng = random.Random(f"{seed}|{posting}")
    return [rng.random() for _ in cvs]


def make_ranker(name: str, seed: int) -> Ranker:
    """Build a built-in ranker by name; the seed only matters for random."""
    if name == "bm25":
        return bm25.score
    return partial(random_ranker, seed)


def ranking_examples(
    examples: list[golden.Example], split: str
) -> list[golden.RankingExample]:
    """Pick the labeled ranking examples of one side of the split."""
    return [
        e
        for e in examples
        if e.kind == "ranking" and e.status == "labeled" and e.split == split
    ]


def evaluate_example(
    ranker: Ranker, example: golden.RankingExample, seed: int
) -> ExampleResult:
    """Rank one pool and measure it.

    Raises:
        ValueError: If a candidate has no CV text, or the ranker returns
            a different number of scores than there are candidates.
    """
    pool = list(example.candidates)
    random.Random(f"{seed}|{example.id}").shuffle(pool)
    if any(candidate.cv_text is None for candidate in pool):
        raise ValueError(f"{example.id}: candidate references not resolved")
    texts = [candidate.cv_text for candidate in pool]
    scores = ranker(example.posting_text, texts)
    if len(scores) != len(pool):
        raise ValueError(f"{example.id}: one score per candidate expected")
    order = metrics.order_by_score(scores)
    grades = [pool[i].relevance for i in order]
    return ExampleResult(
        example.id,
        metrics.ndcg_at_k(grades, K),
        metrics.precision_at_k(grades, K),
        {k: metrics.precision_at_k(grades, k) for k in CUTOFFS},
        {k: metrics.recall_at_k(grades, k) for k in CUTOFFS},
    )


def evaluate(
    ranker: Ranker, examples: list[golden.RankingExample], seed: int = 0
) -> list[ExampleResult]:
    """Evaluate a ranker on a list of ranking examples."""
    return [evaluate_example(ranker, e, seed) for e in examples]


def per_posting(values: dict[str, list[float]]) -> list[float]:
    """Average the repeats of each example into one value per example."""
    return [sum(v) / len(v) for v in values.values()]


def format_summary(name: str, values: list[float]) -> str:
    """Write one metric line: mean, n and the spread."""
    s = metrics.summarize(values)
    label = "95% CI" if s.kind == "ci" else "range"
    return (
        f"{name:10} mean {s.mean:.3f}  n={s.n}  "
        f"{label} {s.low:.3f}-{s.high:.3f}"
    )


def main(argv: list[str] | None = None) -> int:
    """Evaluate a built-in ranker and print the table; return an exit code."""
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--ranker", choices=["random", "bm25"], default="bm25")
    parser.add_argument("--split", choices=["dev", "heldout"], default="dev")
    parser.add_argument(
        "--final",
        action="store_true",
        help="allow the held-out side (the end-of-milestone report only)",
    )
    parser.add_argument("--repeat", type=int, default=1)
    args = parser.parse_args(argv)
    if args.split == "heldout" and not args.final:
        print("The held-out side is for the final report: add --final.")
        return 2
    examples = ranking_examples(golden.load(), args.split)
    if not examples:
        print(f"No labeled ranking examples on the {args.split} side.")
        return 1
    ndcgs: dict[str, list[float]] = {e.id: [] for e in examples}
    cut: dict[str, dict[str, list[float]]] = {}
    for seed in range(args.repeat):
        # Each repeat draws a new shuffle and a new random score set.
        ranker = make_ranker(args.ranker, seed)
        for result in evaluate(ranker, examples, seed):
            ndcgs[result.example_id].append(result.ndcg)
            for k in CUTOFFS:
                for name, got in (
                    (f"P@{k}", result.precision_at[k]),
                    (f"R@{k}", result.recall_at[k]),
                ):
                    cut.setdefault(name, {}).setdefault(
                        result.example_id, []
                    ).append(got)
    print(
        f"ranker {args.ranker}, side {args.split}, "
        f"{len(examples)} postings, {args.repeat} repeats"
    )
    # Repeats are averaged per posting first: the repeats of one posting
    # are not independent examples, so n stays the number of postings.
    print(format_summary("nDCG@5", per_posting(ndcgs)))
    for name, found in cut.items():
        print(format_summary(name, per_posting(found)) + "  (info only)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
