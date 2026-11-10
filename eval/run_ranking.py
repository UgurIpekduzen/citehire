"""Choose the ranking weights on the dev side of the golden set.

The model judges every CV of the dev ranking examples once (the slow
part); the judgements are then reused to score a small grid of weights
(the credit of a partial status and the share of BM25 similarity) at no
model cost. Each setting is evaluated like every other ranker: pools are
shuffled with `--shuffles` seeds so that ties do not favour the order of
the file, and the nDCG@5 is averaged over the postings.

Rule for the choice, fixed before the run: take the setting with the
highest mean nDCG@5, unless it beats the plain one (partial 0.5, no
similarity) by less than PLAIN_MARGIN, in which case keep the plain one.
With five dev postings a smaller difference is within noise.

Dev side only unless `--final`. Needs the model server for the judging.
Run `uv run python -m eval.run_ranking`.
"""

import argparse
import statistics
import sys

from eval import golden, metrics, run_eval
from src.knowledge import job_posting, ranking, requirement_match
from src.knowledge.job_posting import Requirement
from src.knowledge.ranking import Candidate, Weights

PARTIAL_CREDITS = (0.25, 0.5)
SIMILARITY_SHARES = (0.0, 0.25, 0.5)
PLAIN = Weights(partial=0.5, similarity=0.0)
# A setting must beat the plain one by this much nDCG@5 to be chosen.
PLAIN_MARGIN = 0.02


class CachedJudge:
    """Judge every CV with the model once and answer repeats from memory."""

    def __init__(self) -> None:
        """Start with an empty memory."""
        self.memory: dict[tuple[tuple[str, ...], str], object] = {}
        self.seconds: list[float] = []

    def __call__(
        self, requirements: list[Requirement], cv: str
    ) -> requirement_match.CvResult:
        """Return the judgements of a CV; ask the model only the first time."""
        key = (tuple(r.skill for r in requirements), cv)
        if key not in self.memory:
            result = requirement_match.judge_each(requirements, cv)
            self.memory[key] = result
            self.seconds.append(result.seconds)
        return self.memory[key]  # type: ignore[return-value]


class Extractions:
    """Extract the requirements of each posting once and share them.

    The extraction is not repeatable call to call (Ollama reuses cached
    prompt prefixes, so the numbers shift when other prompts come between;
    seen in CITE-178: one posting gave 2 requirements in 7 calls of 8 and
    5 in the other). Every setting of the grid must be scored on the same
    list, or the grid would compare extractions, not weights.
    """

    def __init__(self) -> None:
        """Start with no postings."""
        self.found: dict[str, list[Requirement]] = {}

    def get(self, posting: str) -> list[Requirement]:
        """Return the requirements of a posting, extracting it once."""
        if posting not in self.found:
            result = job_posting.extract(posting)
            self.found[posting] = list(result.requirements)
        return self.found[posting]


class WeightedRanker:
    """A ranker that scores a pool with the real ranking code."""

    def __init__(
        self, judge: CachedJudge, extractions: Extractions, weights: Weights
    ) -> None:
        """Remember the shared judge and extractions and the weights."""
        self.judge = judge
        self.extractions = extractions
        self.weights = weights

    def __call__(self, posting: str, cvs: list[str]) -> list[float]:
        """Score each CV of a pool; return the scores in the given order."""
        pool = [Candidate(f"C-{i}", cv) for i, cv in enumerate(cvs)]
        ranked = ranking.rank_pool(
            posting,
            self.extractions.get(posting),
            pool,
            self.judge,
            self.weights,
        )
        by_pseudonym = {r.pseudonym: r.score for r in ranked}
        return [by_pseudonym[c.pseudonym] for c in pool]


def score_setting(
    ranker: WeightedRanker,
    examples: list[golden.RankingExample],
    shuffles: int,
) -> tuple[float, list[float]]:
    """Return the mean nDCG@5 over postings and the per-posting values."""
    per: dict[str, list[float]] = {e.id: [] for e in examples}
    for seed in range(shuffles):
        for result in run_eval.evaluate(ranker, examples, seed):
            per[result.example_id].append(result.ndcg)
    values = run_eval.per_posting(per)
    return statistics.mean(values), values


def choose(results: dict[Weights, float]) -> Weights:
    """Apply the fixed rule: the best setting unless the plain one is close."""
    best = max(results, key=lambda w: results[w])
    if results[best] - results[PLAIN] < PLAIN_MARGIN:
        return PLAIN
    return best


def main(argv: list[str] | None = None) -> int:
    """Judge the dev pools once, score the grid and print the table."""
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--split", choices=["dev", "heldout"], default="dev")
    parser.add_argument("--final", action="store_true")
    parser.add_argument("--shuffles", type=int, default=100)
    args = parser.parse_args(argv)
    if args.split == "heldout" and not args.final:
        print("The held-out side is for the final report: add --final.")
        return 2
    examples = run_eval.ranking_examples(golden.load(), args.split)
    judge = CachedJudge()
    extractions = Extractions()
    results: dict[Weights, float] = {}
    per_posting: dict[Weights, list[float]] = {}
    print(
        f"side {args.split}, {len(examples)} postings, "
        f"{args.shuffles} shuffles"
    )
    for partial in PARTIAL_CREDITS:
        for share in SIMILARITY_SHARES:
            weights = Weights(partial=partial, similarity=share)
            ranker = WeightedRanker(judge, extractions, weights)
            mean, values = score_setting(ranker, examples, args.shuffles)
            results[weights] = mean
            per_posting[weights] = values
    for posting, items in extractions.found.items():
        print(f"  requirements of {posting[:28]!r}: {len(items)}")
    print(
        f"judged {len(judge.memory)} CVs, "
        f"{statistics.mean(judge.seconds):.2f} s per CV"
    )
    print("\npartial  similarity  nDCG@5   range (min-max over postings)")
    for weights, mean in sorted(results.items(), key=lambda p: -p[1]):
        values = per_posting[weights]
        print(
            f"{weights.partial:7.2f}  {weights.similarity:10.2f}  "
            f"{mean:.3f}   {min(values):.3f}-{max(values):.3f}"
        )
    bm25_only = WeightedRanker(judge, extractions, Weights(similarity=1.0))
    mean, values = score_setting(bm25_only, examples, args.shuffles)
    print(f"\nBM25 only (similarity 1.0): {mean:.3f}")
    chosen = choose(results)
    print(
        f"\nchosen by the rule: partial {chosen.partial}, "
        f"similarity {chosen.similarity} (n={len(examples)} postings)"
    )
    summary = metrics.summarize(per_posting[chosen])
    print(
        f"chosen nDCG@5 {summary.mean:.3f}, "
        f"{summary.kind} {summary.low:.3f}-{summary.high:.3f}"
    )
    print("per posting (chosen):", [round(v, 3) for v in per_posting[chosen]])
    return 0


if __name__ == "__main__":
    sys.exit(main())
