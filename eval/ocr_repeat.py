"""How often the OCR model writes a part of a page twice.

Found on 2026-11-28 while measuring skipped parts: on some pages answered in
time the text holds a part of the page twice, with no error. This module
draws the made-up CVs of `ocr_skip` (one page and long, one and two columns),
reads every page whole, as the application did until it read two columns
apart (`ocr_columns`), and counts what stands in the text
more often than on the page. The texts are kept under data/ so that what the
repeats do, and how to find them, can be tried on the same readings.

Expectations, written on 2026-11-28 before the first page was read:

- fewer than 5 in 100 pages of one column hold a part twice, and more of the
  pages of two columns than of one;
- the pages that do are fuller than the rest (more words);
- the words written again are words of the page, not invented ones.

A page "holds a part twice" when `WRITTEN_AGAIN` words of the page or more
stand in the text beyond their count on the page.

The first run found parts written twice only on long documents of two
columns. Those documents join four texts, and the first eight join the same
CV twice (as written and with its layout broken), so a second set of trials
was added on 2026-11-28 (`read --trials`): long documents of four people with
a clean and with a broken layout, documents holding each CV twice in a row,
and long CVs of one person whose duty lines all differ or come back in job
after job, as people write them. Expectations, written before the CVs of one
person were read: with duty lines that differ no page holds a part twice;
with lines that recur fewer than 5 pages in 100 do; no answer on fewer than 5
in 100.

Steps: `task eval-ocr-repeat -- read` (needs `task up` and the GPU, about 40
minutes; progress lines for `task follow`), `-- read --trials` (about 25
minutes), then `-- report` writes `eval/results/ocr_repeat.md` (counts and
ids, no text).

What this does not do: say how real scans read (clean render, one font), or
tell a word read wrong from one written twice.
"""

import argparse
import json
import random
import statistics
import sys
import time
from collections import Counter
from collections.abc import Callable
from pathlib import Path

from eval import format_pdf, ocr_skip, progress
from src.knowledge import ocr

HERE = Path(__file__).parent
WORK = HERE.parent / "data" / "ocr-repeat"
PAGES_PATH = WORK / "pages.json"
REPORT_PATH = HERE / "results" / "ocr_repeat.md"
# Fewer words than this more often than drawn is a misreading (a word read
# as another one of the page) or a heading, not a part written again.
WRITTEN_AGAIN = 10
SETS = ("one page", "long")
TRIALS_PATH = WORK / "trials.json"
DIFFER = "one person, duty lines differ"
RECUR = "one person, duty lines recur"
TWICE = "each CV twice in a row"
CLEAN = "four people, clean layout"
BROKEN = "four people, broken layout"
TRIALS = (CLEAN, BROKEN, TWICE, DIFFER, RECUR)
# The CVs of one person made for each of the two kinds.
PEOPLE = 12
# Parts of a duty line; three of them make enough lines that none comes back.
VERBS = (
    "Planned",
    "Reviewed",
    "Rebuilt",
    "Documented",
    "Tested",
    "Migrated",
    "Measured",
    "Automated",
    "Designed",
    "Supported",
)
THINGS = (
    "billing reports",
    "the release process",
    "customer records",
    "warehouse orders",
    "the intranet pages",
    "payment checks",
    "backup jobs",
    "access rights",
    "supplier contracts",
    "the support queue",
)
ENDS = (
    "for the finance team",
    "with two new colleagues",
    "across three offices",
    "before the yearly audit",
    "to a written standard",
    "after a failed launch",
    "for outside partners",
    "on a tight schedule",
)
TITLES = (
    "Systems Analyst",
    "Project Coordinator",
    "Operations Lead",
    "IT Specialist",
    "Service Manager",
    "Process Engineer",
)
FIRMS = (
    "Northwind",
    "Bluebird Systems",
    "Harbor Group",
    "Acme Logistics",
    "Lakeside Software",
    "Orchard Labs",
    "Granite Partners",
)
# Duty lines each job of a CV draws from when they are meant to recur.
RECURRING_LINES = 7


def counted(drawn: str, got: str) -> dict:
    """What a page's text holds beyond the page itself."""
    want = Counter(ocr_skip.tokens(drawn))
    have = Counter(ocr_skip.tokens(got))
    more = have - want
    return {
        "page_words": want.total(),
        "read_words": have.total(),
        "again": sum(n for word, n in more.items() if word in want),
        "invented": sum(n for word, n in more.items() if word not in want),
        "stretches": ocr_skip.repeats(drawn, got),
    }


def jobs() -> list[tuple[str, str, str, str]]:
    """Every document to read: set, id, layout, text."""
    return [
        (name, key, layout, text)
        for name, rows in zip(
            SETS, (ocr_skip.sources(), ocr_skip.long_sources()), strict=True
        )
        for key, text in rows
        for layout in format_pdf.LAYOUTS
    ]


def one_person(seed: int, recur: bool) -> str:
    """A made-up long CV of one person, jobs one after another.

    With `recur` every job takes its duty lines from the same few, so lines
    come back from job to job; else no line comes twice. The length is the
    same either way.
    """
    chance = random.Random(seed)
    every = [f"- {v} {t} {e}" for v in VERBS for t in THINGS for e in ENDS]
    chance.shuffle(every)
    pool = every[:RECURRING_LINES]
    lines = ["SUMMARY", "Twenty years in operations and software support.", ""]
    lines.append("EXPERIENCE")
    year = 2026
    for number in range(chance.randint(9, 15)):
        start = year - chance.randint(1, 3)
        title, firm = chance.choice(TITLES), chance.choice(FIRMS)
        lines += [f"{title}, {firm}    {start} - {year}"]
        count = chance.randint(4, 6)
        if recur:
            lines += chance.sample(pool, count)
        else:
            lines += every[7 + number * 6 : 7 + number * 6 + count]
        lines.append("")
        year = start
    lines += ["EDUCATION", f"BSc, Lakeside University, {year - 4} - {year}"]
    return "\n".join(lines)


def trial_sources() -> list[tuple[str, str, str, str]]:
    """The documents of the trials: set, id, layout, text."""
    texts = dict(ocr_skip.sources())
    out = []
    groups = [range(first, first + 4) for first in (1, 5, 9, 13)]
    for name, variant in ((CLEAN, "standard"), (BROKEN, "noisy")):
        for number, group in enumerate(groups, 1):
            joined = "\n\n".join(
                texts[f"format-F{n:02d}-{variant}"] for n in group
            )
            out.append((name, f"{variant}-{number}", "double", joined))
    demos = sorted(k for k in texts if k.startswith("demo-"))
    for number in range(8):
        first, second = demos[2 * number], demos[2 * number + 1]
        joined = "\n\n".join(texts[k] for k in (first, first, second, second))
        out.append((TWICE, f"twice-{number + 1}", "double", joined))
    for name, recur in ((DIFFER, False), (RECUR, True)):
        kind = "recur" if recur else "differ"
        for seed in range(PEOPLE):
            text = one_person(seed, recur)
            out += [
                (name, f"{kind}-{seed + 1:02d}", layout, text)
                for layout in format_pdf.LAYOUTS
            ]
    return out


def read(reader: Callable[[bytes], str], trials: bool = False) -> list[dict]:
    """Draw every CV and read it page by page, keeping the texts.

    With `trials`, the documents of the trials instead, in their own file.
    """
    WORK.mkdir(parents=True, exist_ok=True)
    rows = []
    todo = trial_sources() if trials else jobs()
    target = TRIALS_PATH if trials else PAGES_PATH
    started = time.monotonic()
    for done, (name, key, layout, text) in enumerate(todo, 1):
        pngs = ocr.load_pages(format_pdf.make_pdf(text, layout))
        for number, (png, drawn) in enumerate(
            zip(pngs, ocr_skip.drawn_pages(text, layout), strict=False)
        ):
            place = {"set": name, "id": key, "layout": layout}
            place["page"] = number + 1
            page = "\n".join(drawn)
            try:
                got, halved = ocr.read_whole_or_halved(reader, png)
            except ocr.OcrError:
                rows.append({**place, "failed": True})
                continue
            rows.append(
                {
                    **place,
                    "failed": False,
                    "halved": halved,
                    **counted(page, got),
                    "drawn": page,
                    "text": got,
                }
            )
        target.write_text(json.dumps(rows), encoding="utf-8")
        progress.show("ocr repeat", done, len(todo), started)
    return rows


def twice(row: dict) -> bool:
    """Tell whether a page's text holds a part of the page twice."""
    return not row["failed"] and row["again"] >= WRITTEN_AGAIN


def middle(rows: list[dict]) -> str:
    """The median number of words on these pages."""
    if not rows:
        return "-"
    return f"{statistics.median(r['page_words'] for r in rows):.0f}"


def trial_lines(rows: list[dict]) -> list[str]:
    """The table of the trials: pages by what happened to them."""
    lines = [
        "",
        "## Trials: what sets it off",
        "",
        "A page with no answer whole is read in halves.",
        "",
        "| Documents | Pages | No answer whole | Answered whole with a part "
        "twice | Most words written again |",
        "|---|---|---|---|---|",
    ]
    for name in TRIALS:
        mine = [r for r in rows if r["set"] == name]
        whole = [r for r in mine if not r["failed"] and not r["halved"]]
        lines.append(
            f"| {name} | {len(mine)} | {len(mine) - len(whole)} | "
            f"{sum(twice(r) for r in whole)} | "
            f"{max((r['again'] for r in whole), default=0)} |"
        )
    return lines


def report(rows: list[dict]) -> str:
    """Write the counts; ids only, no text."""
    lines = [
        "# OCR: parts of a page written twice",
        "",
        f"`eval/ocr_repeat.py`, {len(rows)} pages of made-up CVs drawn as "
        "images. The expectations are in the module and were written before "
        f"the first page was read. A page counts when {WRITTEN_AGAIN} of its "
        "words or more stand in the text beyond their count on the page.",
        "",
        "| Set | Layout | Pages | With a part twice | Words on them (median) "
        "| Words on the others (median) |",
        "|---|---|---|---|---|---|",
    ]
    for name in SETS:
        for layout in format_pdf.LAYOUTS:
            mine = [
                r
                for r in rows
                if r["set"] == name
                and r["layout"] == layout
                and not r["failed"]
            ]
            bad = [r for r in mine if twice(r)]
            rest = [r for r in mine if not twice(r)]
            lines.append(
                f"| {name} | {layout} | {len(mine)} | {len(bad)} | "
                f"{middle(bad)} | {middle(rest)} |"
            )
    bad = sorted((r for r in rows if twice(r)), key=lambda r: -r["again"])
    lines += [
        "",
        f"Pages not read: {sum(r['failed'] for r in rows)}. Pages read in "
        f"halves: {sum(r.get('halved', False) for r in rows)}, of which with "
        f"a part twice: {sum(r['halved'] for r in bad)}.",
        *(
            trial_lines(json.loads(TRIALS_PATH.read_text("utf-8")))
            if TRIALS_PATH.exists()
            else []
        ),
        "",
        "## The pages with a part twice",
        "",
        "| Page | Words on the page | Words read | Written again | Not on "
        "the page |",
        "|---|---|---|---|---|",
        *[
            f"| {r['id']} {r['layout']} {r['page']} | {r['page_words']} | "
            f"{r['read_words']} | {r['again']} | {r['invented']} |"
            for r in bad
        ],
        "",
        "## Limits",
        "",
        "- Made-up CVs, one font, a clean render: a real scan differs.",
        "- A word read as another word of the page counts as written again.",
        "",
    ]
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    """Read the pages or write the report."""
    cli = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    cli.add_argument("command", choices=("read", "report"))
    cli.add_argument("--trials", action="store_true")
    args = cli.parse_args(argv)
    if args.command == "read":
        read(ocr.recognise_page, args.trials)
        ocr.unload_model()
        return 0
    rows = json.loads(PAGES_PATH.read_text(encoding="utf-8"))
    text = report(rows)
    REPORT_PATH.write_text(text, encoding="utf-8")
    print(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
