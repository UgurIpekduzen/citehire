"""Are the years counted from a read or wrapped CV those of the typed one.

Found on 2026-11-30: on the format set the years counted from a CV read from
a PDF differed from those of the same CV as typed in 11 of 128 counts, too
many in some and too few in others. The application counts years only from
read text, so a difference is a requirement met or lost by how a file was
drawn.

The standard and noisy CVs of the format set are counted for every years
requirement of theirs and for "experience" (the whole CV), typed, wrapped at
two widths (as `eval/format_pdf.py` wraps them before drawing) and as the
OCR model read them (`results/format_pdf_texts.json`, kept from
`task eval-format-pdf`). No model runs.

Causes seen before any change: a date cut from the line of its study was
counted as work by the count of the whole CV, which did not join cut lines
as the count of a thing does; a degree and the summary beside it, glued into
one line, made the study a job; two columns of the noisy shape came out
mixed line by line; and a stated figure counts for any thing on its line,
also from another sentence, which a wrapped line does not keep.

Expectations, written on 2026-11-30 before the first two causes were fixed:

- no count of a typed text changes;
- of the 11 differences of the PDF read, 8 go: those of the CVs F03, F05,
  F07 (two), F09, F12 and F16 (two);
- three stay: the two of mixed columns and the one of the stated figure;
- no source has more differences than before.

For the model runs after the change, written before them: the format set
stays at 140 cells of 144 or more in each of its shapes; read from PDF, the
standard and noisy CVs are as expected in as many cells as in the report
kept before the change or more, one cell of the judge's own variation aside
(standard 142 and 140, noisy 140 and 138, one and two columns); the demo
check has 68 of 75 or more with no difference not accepted.

Steps: `task eval-years-read` writes `eval/results/years_read.md`.

What this does not do: say which count is right (the typed one is the
reference, also where its own reading of a line is lenient), or read real
CVs.
"""

import json
import sys
from datetime import date
from pathlib import Path

from eval import format_pdf, format_set
from src.knowledge import experience

HERE = Path(__file__).parent
TEXTS_PATH = HERE / "results" / "format_pdf_texts.json"
REPORT_PATH = HERE / "results" / "years_read.md"
# The day "present" means, so the counts do not move with the calendar.
TODAY = date(2026, 11, 30)
WHOLE = "experience"
SOURCES = ("wrapped at 78", "wrapped at 40", "read from PDF")
# Differences counted by this module before the change of 2026-11-30.
BEFORE = {"wrapped at 78": 2, "wrapped at 40": 7, "read from PDF": 11}


def years(text: str, scope: str) -> float | None:
    """The years counted for a scope, None when unknown."""
    shown = experience.years_for(text, scope, TODAY)
    return shown.years if shown else None


def scopes_of(item: dict) -> list[str]:
    """What a CV is counted for: its years requirements and the whole."""
    return [c["skill"] for c in item["cells"] if c.get("min_years")] + [WHOLE]


def compared(items: list[dict], read: dict[str, str]) -> dict[str, list]:
    """Each source's counts next to the typed ones.

    Args:
        items: The format set's items of the shapes drawn as PDF.
        read: The text read from each PDF, by "id|shape|layout".

    Returns:
        By source, (name, scope, typed years, years of the source).
    """
    rows: dict[str, list] = {source: [] for source in SOURCES}
    for item in items:
        name = item["id"].split("-")[0]
        shape = item["variant"]
        texts = [
            (
                f"wrapped at {width}",
                "",
                "\n".join(format_pdf.wrap(item["text"], width)),
            )
            for width in (78, 40)
        ]
        texts += [
            ("read from PDF", layout, read[f"{name}|{shape}|{layout}"])
            for layout in format_pdf.LAYOUTS
        ]
        for scope in scopes_of(item):
            typed = years(item["text"], scope)
            for source, layout, text in texts:
                label = f"{name} {shape} {layout}".strip()
                rows[source].append((label, scope, typed, years(text, scope)))
    return rows


def differing(rows: list) -> list:
    """The counts that are not the typed one."""
    return [r for r in rows if r[2] != r[3]]


def report(rows: dict[str, list]) -> str:
    """Differences by source, each named; no text of a CV."""
    lines = [
        "# Years of a read or wrapped CV against the typed one",
        "",
        "`eval/years_read.py`, the standard and noisy CVs of the format set. "
        "No model. The expectations are in the module.",
        "",
        "| Source | Counts | Differ before the change | Differ now | Higher "
        "| Lower or unknown |",
        "|---|---|---|---|---|---|",
    ]
    for source, found in rows.items():
        wrong = differing(found)
        higher = sum((r[3] or 0) > (r[2] or 0) for r in wrong)
        lines.append(
            f"| {source} | {len(found)} | {BEFORE.get(source, '-')} | "
            f"{len(wrong)} | {higher} | {len(wrong) - higher} |"
        )
    lines += ["", "## Counts that differ now", ""]
    for source, found in rows.items():
        lines += [
            f"- {source}, {label}, {scope}: typed {typed}, counted {got}"
            for label, scope, typed, got in differing(found)
        ]
    lines += [
        "",
        "## Limits",
        "",
        "- Made-up CVs drawn in one font on plain pages; the kept PDF texts "
        "are of one reading by the OCR model.",
        "- The noisy shape is two columns typed on shared lines; drawn, it "
        "is wrapped as running text, which no real two column page is.",
        "- The typed count is the reference, not a judgement of what is "
        "right.",
        "",
    ]
    return "\n".join(lines)


def read_texts() -> dict[str, str]:
    """The kept PDF texts."""
    kept = json.loads(TEXTS_PATH.read_text(encoding="utf-8"))
    return {k: v if isinstance(v, str) else v["text"] for k, v in kept.items()}


def main() -> int:
    """Write the report."""
    items = [
        i for i in format_set.read_items() if i["variant"] in format_pdf.SHAPES
    ]
    text = report(compared(items, read_texts()))
    REPORT_PATH.write_text(text, encoding="utf-8")
    print(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
