"""Measure the requirement judgement on the golden set's ranking examples.

The model judges every requirement of a posting against every CV of a
pool (one call per requirement; the other way, one call per CV, was
measured and dropped). The run uses the dev ranking examples
of the golden set, with BM25 and a random ranker for reference, and
reports:

- how well each ranks (nDCG@5, main; P@5 for information), through a plain
  score: weight 2 for a required requirement and 1 for a preferred one,
  met 1, partial 0.5, anything else 0 (a later step replaces this with the
  real aggregation);
- time and calls per CV;
- how often an answer could not be used: a requirement the model skipped,
  an answer that did not fit, a quote that is not in the CV;
- how often the same input gives the same statuses on a repeat.

The CVs of the golden set are written by hand and hold no identity. Dev
side only unless `--final` is given. Needs the model server. A run of the
plain judge on the dev side adds a line to the history the System page
reads (`eval/check_history.py`), and each CV waits while a person's request
uses the model.
Run `uv run python -m eval.run_matching`.
"""

import argparse
import statistics
import sys
import time
from collections import Counter
from functools import partial
from pathlib import Path

from eval import check_history, golden, metrics, progress, run_eval
from src import model_busy
from src.knowledge import job_posting, requirement_match
from src.knowledge.job_posting import Requirement

JUDGES = {
    "each": requirement_match.judge_each,
    "review": partial(requirement_match.judge_each, review=True),
}
WEIGHT = {"required": 2.0, "preferred": 1.0}
CREDIT = {"met": 1.0, "partial": 0.5, "not_met": 0.0, "unknown": 0.0}


def plain_score(
    requirements: list[Requirement],
    judgements: tuple[requirement_match.Judgement, ...],
) -> float:
    """Score one CV from its judgements with the plain weights."""
    total = sum(WEIGHT[r.importance] for r in requirements)
    if not total:
        return 0.0
    earned = sum(
        WEIGHT[r.importance] * CREDIT[j.status]
        for r, j in zip(requirements, judgements, strict=True)
    )
    return earned / total


class MatchRanker:
    """A ranker that judges every CV of a pool and scores it.

    It keeps what it saw (each judgement, the calls and the time) so the
    run can report on it afterwards.
    """

    def __init__(self, method: str) -> None:
        """Make a ranker that asks the model in the given way."""
        self.method = method
        self.requirements: dict[str, list[Requirement]] = {}
        self.cells: dict[tuple[str, str, str], list[str]] = {}
        self.notes: Counter[str] = Counter()
        self.first_notes: Counter[str] = Counter()
        self.statuses: Counter[str] = Counter()
        self.seconds: list[float] = []
        self.calls: list[int] = []
        # For the progress line: pools to rank in all, and when it began.
        self.total_pools = 0
        self.started = time.monotonic()
        self.pools_done = 0

    def extract(self, posting: str) -> list[Requirement]:
        """Extract the requirements of a posting once and keep them."""
        if posting not in self.requirements:
            model_busy.wait_while_busy()
            found = job_posting.extract(posting)
            self.requirements[posting] = list(found.requirements)
        return self.requirements[posting]

    def __call__(self, posting: str, cvs: list[str]) -> list[float]:
        """Score each CV of a pool for a posting."""
        requirements = self.extract(posting)
        scores = []
        for cv in cvs:
            model_busy.wait_while_busy()
            result = JUDGES[self.method](requirements, cv)
            self.seconds.append(result.seconds)
            self.calls.append(result.calls)
            for requirement, judgement in zip(
                requirements, result.judgements, strict=True
            ):
                key = (posting, cv, requirement.skill)
                self.cells.setdefault(key, []).append(judgement.status)
                self.statuses[judgement.status] += 1
                # The warning about a figure stated apart changes no answer.
                said = judgement.note.split(requirement_match.APART)[0]
                if said:
                    self.notes[said.rstrip("; ").split(":")[-1].strip()] += 1
                if judgement.first_note:
                    self.first_notes[
                        judgement.first_note.split(":")[-1].strip()
                    ] += 1
            scores.append(plain_score(requirements, result.judgements))
        self.pools_done += 1
        progress.show(
            f"matching {self.method}",
            self.pools_done,
            self.total_pools,
            self.started,
        )
        return scores


def run_method(
    ranker: run_eval.Ranker, examples: list[golden.RankingExample], repeat: int
) -> tuple[list[float], list[float], dict[str, list[float]]]:
    """Evaluate a ranker `repeat` times.

    Returns the per-posting nDCG@5, the per-posting P@5 and the
    per-posting P@k and R@k for each cut-off of `run_eval.CUTOFFS`.
    """
    if isinstance(ranker, MatchRanker):
        ranker.total_pools = len(examples) * repeat
    ndcg: dict[str, list[float]] = {e.id: [] for e in examples}
    prec: dict[str, list[float]] = {e.id: [] for e in examples}
    cut: dict[str, dict[str, list[float]]] = {}
    for seed in range(repeat):
        for result in run_eval.evaluate(ranker, examples, seed):
            ndcg[result.example_id].append(result.ndcg)
            prec[result.example_id].append(result.precision)
            for k in run_eval.CUTOFFS:
                for name, got in (
                    (f"P@{k}", result.precision_at[k]),
                    (f"R@{k}", result.recall_at[k]),
                ):
                    cut.setdefault(name, {}).setdefault(
                        result.example_id, []
                    ).append(got)
    return (
        run_eval.per_posting(ndcg),
        run_eval.per_posting(prec),
        {name: run_eval.per_posting(found) for name, found in cut.items()},
    )


def cutoff_line(cut: dict[str, list[float]]) -> str:
    """Write the mean of each precision and recall at k on one line."""
    return "  " + ", ".join(
        f"{name} {statistics.mean(values):.3f}" for name, values in cut.items()
    )


def repeat_stability(
    cells: dict[tuple[str, str, str], list[str]],
) -> tuple[int, int]:
    """Count the cells that got the same status on every repeat."""
    same = sum(len(set(values)) == 1 for values in cells.values())
    return same, len(cells)


def unstable_cells(
    cells: dict[tuple[str, str, str], list[str]],
    examples: list[golden.RankingExample],
) -> list[str]:
    """Name the cells whose status changed between repeats.

    A cell is written as the example id, the candidate's place in the
    golden set, the requirement and the statuses in the order of the
    repeats. No CV text is printed.
    """
    names = {}
    for example in examples:
        for place, candidate in enumerate(example.candidates):
            names[(example.posting_text, candidate.cv_text)] = (
                f"{example.id} candidate {place}"
            )
    return [
        f"{names[(posting, cv)]}, {skill}: {' / '.join(values)}"
        for (posting, cv, skill), values in cells.items()
        if len(set(values)) > 1
    ]


def main(argv: list[str] | None = None) -> int:
    """Run the comparison and print the table."""
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--split", choices=["dev", "heldout"], default="dev")
    parser.add_argument("--final", action="store_true")
    parser.add_argument("--repeat", type=int, default=2)
    parser.add_argument(
        "--method",
        choices=["each", "review", "both"],
        default="each",
        help="each: the plain judge; review: with the critic's second "
        "question; both: one after the other",
    )
    parser.add_argument(
        "--history", type=Path, default=check_history.HISTORY_PATH
    )
    args = parser.parse_args(argv)
    if args.split == "heldout" and not args.final:
        print("The held-out side is for the final report: add --final.")
        return 2
    examples = run_eval.ranking_examples(golden.load(), args.split)
    print(f"side {args.split}, {len(examples)} postings, repeat {args.repeat}")
    runs: dict[str, MatchRanker] = {}
    started = time.monotonic()
    numbers: dict[str, float] = {}
    methods = list(JUDGES) if args.method == "both" else [args.method]
    for method in methods:
        ranker = MatchRanker(method)
        ndcg, prec, cut = run_method(ranker, examples, args.repeat)
        runs[method] = ranker
        summary = metrics.summarize(ndcg)
        print(
            f"\n{method}: nDCG@5 {summary.mean:.3f} "
            f"(range {summary.low:.3f}-{summary.high:.3f}, n={summary.n}), "
            f"P@5 {statistics.mean(prec):.3f}"
        )
        print(cutoff_line(cut))
        print(
            f"  per CV: {statistics.mean(ranker.seconds):.2f} s, "
            f"{statistics.mean(ranker.calls):.1f} calls "
            f"(n={len(ranker.seconds)} CVs)"
        )
        print(f"  statuses: {dict(ranker.statuses)}")
        total = sum(ranker.statuses.values())
        after = sum(ranker.notes.values())
        print(f"  answers not used as given: {dict(ranker.notes)}")
        if method == "review":
            first = sum(ranker.first_notes.values())
            print(
                f"  of {total} judgements: {first} were not trusted at "
                f"first ({first / total:.1%}) {dict(ranker.first_notes)}; "
                f"{after} still were after the second question "
                f"({after / total:.1%})"
            )
        same, total = repeat_stability(ranker.cells)
        if method == "each":
            numbers = {
                "ndcg": summary.mean,
                "precision": statistics.mean(prec),
                "postings": summary.n,
                "repeat": args.repeat,
                "cvs": len(ranker.seconds) // args.repeat,
            }
        print(f"  same status on every repeat: {same} of {total} cells")
        for line in unstable_cells(ranker.cells, examples):
            print(f"    changed: {line}")
    for name in ("bm25", "random"):
        ndcg, prec, cut = run_method(
            run_eval.make_ranker(name, 0), examples, args.repeat
        )
        summary = metrics.summarize(ndcg)
        print(
            f"\n{name} (reference): nDCG@5 {summary.mean:.3f} "
            f"(range {summary.low:.3f}-{summary.high:.3f}), "
            f"P@5 {statistics.mean(prec):.3f}"
        )
        print(cutoff_line(cut))
        if name == "bm25":
            # The plain word match, to read the model's number against.
            numbers["bm25"] = summary.mean
    # The held-out side is never part of a history a person tunes against.
    if args.split == "dev" and "ndcg" in numbers:
        check_history.append(
            "match", numbers, time.monotonic() - started, args.history
        )
    return 0


if __name__ == "__main__":
    sys.exit(main())
