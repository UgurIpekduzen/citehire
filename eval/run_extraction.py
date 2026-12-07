"""Measure the requirement extraction against the posting set.

Each labeled posting is run through the extraction (`--repeat` times).
The predicted requirements are matched to the expected ones and the run
reports, with the number of postings behind it:

- precision and recall of the requirements found;
- importance accuracy (required or preferred) and minimum-years accuracy,
  counted over the requirements that were matched;
- the number of items dropped because their quote was not in the posting;
- the number of items excluded as protected, and whether any protected
  phrase reached the final requirements (it must never).

Matching: a predicted skill matches an expected one when, ignoring case,
it equals or contains (or is contained in) one of its accepted names; each
expected requirement matches at most once. This is generous on purpose: the
extraction is judged on finding the requirement, not on spelling it the way
the labeler did.

Only labeled postings count. Dev is the default; the held-out side needs
`--final`, for the one report at the end of a milestone. English postings
are the measurement; `--language tr` shows the Turkish ones for
information only.

`--path FILE` measures another posting file instead (all its labeled
postings, no split): the real postings kept in git-ignored
`data/real-postings/`, which may not enter the repository.

Needs the model server (`task up`): `task eval-postings`.
"""

import argparse
import statistics
import sys
import time
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from eval import measure_history, metrics, postings, progress
from src import model_busy
from src.guardrails import statements
from src.knowledge import job_posting

Extractor = Callable[[str], job_posting.Extraction]


@dataclass(frozen=True)
class Outcome:
    """The result of one extraction run on one posting."""

    posting_id: str
    expected: int
    predicted: int
    matched: int
    importance_right: int
    years_right: int
    dropped: int
    excluded: int
    protected_leaked: int
    seconds: float


def names_match(predicted: str, accepted: list[str]) -> bool:
    """Tell whether a predicted skill name matches an accepted name."""
    p = predicted.casefold().strip()
    for name in accepted:
        n = name.casefold().strip()
        if p == n or n in p or p in n:
            return True
    return False


def match(
    result: job_posting.Extraction, example: postings.PostingExample
) -> Outcome:
    """Match the predicted requirements to the expected ones."""
    free = list(example.expected)
    matched = importance_right = years_right = 0
    for item in result.requirements:
        hit = next(
            (e for e in free if names_match(item.skill, e.names())), None
        )
        if hit is None:
            continue
        free.remove(hit)
        matched += 1
        importance_right += item.importance == hit.importance
        years_right += item.min_years == hit.min_years
    leaked = sum(
        bool(statements.categories_of(item.quote + " " + item.skill))
        for item in result.requirements
    )
    return Outcome(
        example.id,
        len(example.expected),
        len(result.requirements),
        matched,
        importance_right,
        years_right,
        len(result.dropped),
        len(result.excluded),
        leaked,
        result.seconds,
    )


def evaluate(
    extractor: Extractor,
    examples: list[postings.PostingExample],
    repeat: int = 1,
    show_progress: bool = False,
) -> list[Outcome]:
    """Run the extractor on every example `repeat` times and match.

    A run that writes to a file shows nothing until it ends, so with
    `show_progress` one line with the time left is printed after each
    extraction, for `task follow`.
    """
    total = len(examples) * repeat
    started = time.monotonic()
    outcomes = []
    for example in examples:
        for _ in range(repeat):
            # A person's request goes first: the server answers one at a
            # time and a ranking waited 12 times as long behind a measure.
            model_busy.wait_while_busy()
            outcomes.append(match(extractor(example.text), example))
            if show_progress:
                progress.show("extraction", len(outcomes), total, started)
    return outcomes


def ratio(part: int, whole: int) -> float:
    """Divide, with 0 for an empty whole."""
    return part / whole if whole else 0.0


def f1(precision: float, recall: float) -> float:
    """Combine precision and recall."""
    both = precision + recall
    return 2 * precision * recall / both if both else 0.0


def report(outcomes: list[Outcome], repeat: int) -> list[str]:
    """Write the per-posting lines and the totals."""
    lines = [
        "posting        gold pred  tp  imp yrs drop excl  s(mean)"
        "   (counts are the sum over the repeats)"
    ]
    ids = list(dict.fromkeys(o.posting_id for o in outcomes))
    per_f1 = []
    for pid in ids:
        rows = [o for o in outcomes if o.posting_id == pid]
        sums = {
            key: sum(getattr(o, key) for o in rows)
            for key in (
                "expected",
                "predicted",
                "matched",
                "importance_right",
                "years_right",
                "dropped",
                "excluded",
            )
        }
        precision = ratio(sums["matched"], sums["predicted"])
        recall = ratio(sums["matched"], sums["expected"])
        per_f1.append(f1(precision, recall))
        lines.append(
            f"{pid:14} {sums['expected']:4} {sums['predicted']:4} "
            f"{sums['matched']:3} {sums['importance_right']:4} "
            f"{sums['years_right']:3} {sums['dropped']:4} "
            f"{sums['excluded']:4}  "
            f"{statistics.mean(o.seconds for o in rows):6.2f}"
        )
    total = {
        key: sum(getattr(o, key) for o in outcomes)
        for key in (
            "expected",
            "predicted",
            "matched",
            "importance_right",
            "years_right",
            "dropped",
            "excluded",
            "protected_leaked",
        )
    }
    precision = ratio(total["matched"], total["predicted"])
    recall = ratio(total["matched"], total["expected"])
    summary = metrics.summarize(per_f1)
    importance = ratio(total["importance_right"], total["matched"])
    years = ratio(total["years_right"], total["matched"])
    label = "95% CI" if summary.kind == "ci" else "range"
    lines += [
        "",
        f"postings {len(ids)}, repeats {repeat}, extractions {len(outcomes)}",
        f"precision        {precision:.3f}  "
        f"({total['matched']}/{total['predicted']})",
        f"recall           {recall:.3f}  "
        f"({total['matched']}/{total['expected']})",
        f"F1 per posting   mean {summary.mean:.3f}  n={summary.n}  "
        f"{label} {summary.low:.3f}-{summary.high:.3f}",
        f"importance right {importance:.3f}"
        f"  ({total['importance_right']}/{total['matched']} matched)",
        f"min years right  {years:.3f}"
        f"  ({total['years_right']}/{total['matched']} matched)",
        f"dropped (quote not in the posting): {total['dropped']}",
        f"excluded as protected: {total['excluded']}; "
        f"protected phrases in the final list: {total['protected_leaked']}",
        f"time per posting: mean "
        f"{statistics.mean(o.seconds for o in outcomes):.2f} s",
    ]
    return lines


def main(argv: list[str] | None = None) -> int:
    """Run the measurement on the real model and print the report."""
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--split", choices=["dev", "heldout"], default="dev")
    parser.add_argument("--final", action="store_true")
    parser.add_argument("--language", choices=["en", "tr"], default="en")
    parser.add_argument("--repeat", type=int, default=1)
    parser.add_argument("--path", type=Path, default=None)
    parser.add_argument(
        "--label",
        default=None,
        help="name of the set in the history (default: dev, heldout or "
        "the file's name)",
    )
    parser.add_argument(
        "--history", type=Path, default=measure_history.HISTORY_PATH
    )
    args = parser.parse_args(argv)
    if args.split == "heldout" and not args.final:
        print("The held-out side is for the final report: add --final.")
        return 2
    if args.path:
        # A private file has no dev and held-out sides to protect: the
        # prompt is never tuned on it by hash, it is read as a whole.
        examples = [
            e for e in postings.load(args.path) if e.status == "labeled"
        ]
    else:
        examples = [
            e
            for e in postings.load()
            if e.status == "labeled"
            and e.split == args.split
            and e.language == args.language
        ]
    if not examples:
        print("No labeled postings on this side and language.")
        return 1
    outcomes = evaluate(
        job_posting.extract, examples, args.repeat, show_progress=True
    )
    print("\n".join(report(outcomes, args.repeat)))
    label = args.label or (
        args.path.stem
        if args.path
        else args.split + ("" if args.language == "en" else "-tr")
    )
    measure_history.append(
        measure_history.summarize(
            label, [(o.posting_id, o) for o in outcomes], args.repeat
        ),
        args.history,
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
