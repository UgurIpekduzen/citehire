"""Which read CVs still hold ranges of dates apart from their jobs.

When the OCR model parts a range of dates from its job (dates at the right
edge, in a column at the left) and the guide reading (`date_places.py`)
cannot put it back, the count of years has no role for that job and the
requirement comes out unknown. Nothing marked such a CV, so a person had
no reason to look. This module tries rules that read the text after the
guide and mark a CV with a range left apart; the text is not changed.

The cases are the readings kept by `eval/ocr_dates.py` (`data/ocr-dates`):
each page read as drawn (`first`) and with the guide (`got`), both kept, and
for the study, unseen and header pages the jobs drawn on them, so whether a
range is with its job, away from it or lost is known (`ocr_dates.fate`). A
page "should be marked" when a range is away from its job, "should not"
when every range is with its job; a page that only lost a range is counted
apart (a lost range leaves nothing in the text to see). The study pages are
the ones a rule may be chosen on; the unseen and header pages are held out
and looked at once, for the rule chosen. The pages of other layouts and of
the skip study (`harm`, `skip`) have no jobs to compare with: what a rule
marks there is counted and read by hand. The texts of the format set, the
demo and the other sets of `eval/`, typed with every range beside its job,
and the format set's CVs drawn as PDFs and read by the OCR model
(`format_pdf_texts.json`) should not be marked. No model runs.

Rules, for a line that holds ranges of dates and nothing else:

- run: the line next to it, blank lines aside, holds dates alone too;
- lonely: neither the line before it nor the line after it, blank lines
  aside, is a job's line (words, not a bullet, not starting with a small
  letter);
- either: run or lonely.

Expectations, written on 2026-12-02 before any rule was run:

- on the study pages, "lonely" and "either" mark 90 in 100 or more of the
  pages that should be marked; "run" marks fewer, as a page of one job has
  no run;
- no rule marks more than 2 in 100 of the study pages that should not be;
- held out, the rule chosen marks no fewer than 80 in 100 of the pages that
  should be and no more than 2 in 100 of those that should not;
- the rule chosen marks none of the typed texts;
- the rule chosen is the one with the fewest pages wrong on the study pages
  (missed and marked wrongly together); on a tie, "run", the narrowest.

Result of 2026-12-02: on the study pages "lonely" and "either" marked 122
of 122 pages that should be marked and "run" 86; none marked any of 729
that should not be. "lonely" and "either" tied with no page wrong, and the
narrower, "lonely", was chosen; "run", which the tie rule named, was not
in the tie. Held out, "lonely" marked 32 of 40 that should be and 0 of 86
that should not (the held out rows of the other rules were printed too and
seen: "either" marked 36). It missed a range under a line of contacts (a
phone number has figures, so it reads as words) and a run of dates under a
heading whose last range stands over a job's title. It marked none of 550
typed and PDF-read texts. On the pages of other layouts and the skip study
it marked 15 of 170: read by hand, each holds a range after the duties or
in a run, 27 of 28 ranges stood beside a job where drawn and one was read
with other figures than drawn. No page that only lost a range was marked.

Steps: `task eval-dates-apart` writes `eval/results/dates_apart.md`.

What this does not do: read a page; see a range lost from the text; see a
range the guide put beside the wrong job.
"""

import json
import sys
from collections.abc import Callable
from pathlib import Path

from eval import demo_set, ocr_dates
from src.knowledge import date_places

REPORT_PATH = Path(__file__).parent / "results" / "dates_apart.md"
HERE = Path(__file__).parent


def run(lines: list[str], at: int) -> bool:
    """A line of dates next to another line of dates."""
    return any(
        line and date_places.dates_alone(line)
        for line in date_places.neighbours(lines, at)
    )


def either(lines: list[str], at: int) -> bool:
    """Run or lonely."""
    return run(lines, at) or date_places.lonely(lines, at)


RULES: dict[str, Callable[[list[str], int], bool]] = {
    "run": run,
    "lonely": date_places.lonely,
    "either": either,
}


def marked(text: str, rule: Callable[[list[str], int], bool]) -> bool:
    """Tell whether a rule marks a text."""
    lines = text.splitlines()
    return any(
        date_places.dates_alone(line) and rule(lines, n)
        for n, line in enumerate(lines)
    )


def truth(row: dict, text: str) -> str:
    """Tell whether a reading should be marked: mark, clean or lost."""
    fates = [ocr_dates.fate(job, text) for job in row["wanted"]]
    if "away" in fates:
        return "mark"
    return "lost" if "lost" in fates else "clean"


def labelled(path: Path) -> list[tuple[str, str]]:
    """(truth, text) for both readings of every page of a set."""
    found = []
    for row in json.loads(path.read_text(encoding="utf-8")):
        for way in ("first", "got"):
            if row.get(way):
                found.append((truth(row, row[way]), row[way]))
    return found


def unlabelled(path: Path) -> list[str]:
    """The readings with the guide of a set with no jobs to compare with."""
    rows = json.loads(path.read_text(encoding="utf-8"))
    return [row["got"] for row in rows if row.get("got")]


def typed() -> list[str]:
    """The CV texts of the sets of `eval/`, of the demo and read PDFs."""
    texts = [c.text for c in demo_set.CANDIDATES]
    # The format set's CVs drawn as PDFs and read by the OCR model.
    read = json.loads(
        (HERE / "results" / "format_pdf_texts.json").read_text("utf-8")
    )
    texts += [text for text in read.values() if isinstance(text, str)]
    for path in sorted(HERE.glob("*.jsonl")):
        for line in path.read_text(encoding="utf-8").splitlines():
            try:
                row = json.loads(line)
            except ValueError:
                continue
            if isinstance(row, dict):
                texts += [
                    row[key]
                    for key in ("text", "cv", "cv_text")
                    if isinstance(row.get(key), str)
                ]
    return texts


def scored(cases: list[tuple[str, str]], rule: Callable) -> dict[str, int]:
    """Counts of pages by truth and by whether the rule marked them."""
    counts = dict.fromkeys(("mark", "clean", "lost"), 0)
    hits = dict.fromkeys(("mark", "clean", "lost"), 0)
    for kind, text in cases:
        counts[kind] += 1
        hits[kind] += marked(text, rule)
    return {
        **counts,
        "found": hits["mark"],
        "wrong": hits["clean"],
        "lost marked": hits["lost"],
    }


def report() -> str:
    """Write what each rule marks on each set."""
    study = labelled(ocr_dates.PAGES_PATH)
    held = labelled(ocr_dates.UNSEEN_PATH) + labelled(ocr_dates.HEADER_PATH)
    others = unlabelled(ocr_dates.HARM_PATH) + unlabelled(ocr_dates.SKIP_PATH)
    texts = typed()
    lines = [
        "# Ranges of dates left apart from their jobs",
        "",
        "`eval/dates_apart.py`, the readings kept by `eval/ocr_dates.py` "
        "(each page as drawn and with the guide); the expectations and the "
        "rules are in the module. Held out is shown for every rule, but "
        "only the chosen rule's is read.",
        "",
        "| Rule | Set | Should be marked | Marked | Should not | Marked "
        "wrongly | Only lost | Marked | Other layouts and skip marked | "
        "Typed texts marked |",
        "|---|---|---|---|---|---|---|---|---|---|",
    ]
    for name, rule in RULES.items():
        for label, cases in (("study", study), ("held out", held)):
            c = scored(cases, rule)
            extra = (
                f"{sum(marked(t, rule) for t in others)} of {len(others)} | "
                f"{sum(marked(t, rule) for t in texts)} of {len(texts)}"
                if label == "study"
                else "- | -"
            )
            lines.append(
                f"| {name} | {label} | {c['mark']} | {c['found']} | "
                f"{c['clean']} | {c['wrong']} | {c['lost']} | "
                f"{c['lost marked']} | {extra} |"
            )
    lines.append("")
    return "\n".join(lines)


def main() -> int:
    """Score every rule and write the report."""
    text = report()
    REPORT_PATH.write_text(text, encoding="utf-8")
    print(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
