"""How often the OCR model parts the dates from the job beside them.

A page with its dates in a column of their own at the left lost one on
2026-11-29, with no error and no mark. This module draws made-up pages with
a few or many jobs, the dates at the left, at the right edge or on the
title's own line, in four shapes of date, reads them as the application
does, and says for every drawn range whether it came out with its job, came
out away from it, or was lost; then what that does to the years the code
counts, and whether the page was marked "read in part".

Expectations, written on 2026-11-30 before any page was read (one page, the
one the fault was found on, had been read again):

- at the left, a page of 1 or 2 jobs loses a date more often than a page of
  5 jobs or more, and pages of 8 or more lose fewer than 2 ranges in 100;
- at the right edge and on the title's line, fewer than 2 ranges in 100 are
  lost at any size;
- no page that lost a range is marked;
- where a range is lost, the years counted for the CV are fewer.

Result of 2026-12-01 (432 pages): the first, second and fourth held. The
third failed: 2 of the 13 pages with a loss were marked. What none of them
foresaw: at the right edge the model writes the dates of a whole page after
all its jobs (600 of 744 ranges away from their job, 578 of 744 jobs with no
years for their role), on short and on long duty lines, and the page is not
marked. At the left 16 ranges were lost, all on pages of one to three jobs
with no heading.

A change was tried and not added (2026-12-01): closing the blank between a
date and its line in the page's picture before it is read. On the pages it
was shaped on every one of 1488 ranges then came with its job. On pages it
was not shaped on it did harm where it changed nothing: with only rows below
a header moved, the model read the header itself otherwise or left it out
(40 header pages: 7 identity values found without the change were not found
with it, 3 names went from guessed to uncertain, 3 pages held fewer words;
no value was left in a content that may reach the model). An earlier form
left a name in the content of 3 pages, which the separation held back as
uncertain, and lost every date of a page with a city beside each date. What
the model reads hangs on the whole picture, so the application reads pages
as they are drawn.

Steps: `task eval-ocr-dates -- read` (needs `task up` and the GPU, under an
hour; progress lines for `task follow`), `-- report` writes
`eval/results/ocr_dates.md` (counts, no text).

What this does not do: try a real scan, a ruled or shaded column, another
font, or dates under a title; the pages of the tried change are not drawn
here any more.
"""

import argparse
import json
import random
import re
import sys
import time
from collections.abc import Callable
from datetime import date
from itertools import product
from pathlib import Path

from eval import format_pdf, ocr_cases, ocr_columns, ocr_repeat, progress
from src.knowledge import experience, ocr

HERE = Path(__file__).parent
WORK = HERE.parent / "data" / "ocr-dates"
PAGES_PATH = WORK / "pages.json"
REPORT_PATH = HERE / "results" / "ocr_dates.md"
# A fixed day, so "present" counts the same on every run.
TODAY = date(2026, 11, 30)
JOBS = (1, 2, 3, 5, 8, 12)
PLACES = ("left", "right", "inline")
SHAPES = ("years", "numbers", "names", "present")
# A first page opens with a heading; a continuation page does not.
HEADINGS = (False, True)
SEEDS = 3
MONTHS = ("Jan", "Mar", "Jun", "Sep")


def span_text(shape: str, start: int, end: int, newest: bool) -> str:
    """A range of years written in one of the shapes."""
    if shape == "numbers":
        return f"03/{start} - 05/{end}"
    if shape == "names":
        month = MONTHS[start % len(MONTHS)]
        return f"{month} {start} - {month} {end}"
    if shape == "present" and newest:
        return f"{start} - present"
    return f"{start} - {end}"


def jobs_of(seed: int, count: int, shape: str) -> list[dict]:
    """Made-up jobs, newest first, no two sharing a year range or a title."""
    chance = random.Random(seed * 100 + count)
    titles = chance.sample(
        [(t, f) for t in ocr_repeat.TITLES for f in ocr_repeat.FIRMS], count
    )
    year = TODAY.year - chance.randint(0, 2)
    jobs = []
    for number, (title, firm) in enumerate(titles):
        newest = number == 0
        end = TODAY.year if shape == "present" and newest else year
        start = end - 2
        duty = (
            f"- {chance.choice(ocr_repeat.VERBS)} "
            f"{chance.choice(ocr_repeat.THINGS)} "
            f"{chance.choice(ocr_repeat.ENDS)}"
        )
        jobs.append(
            {
                "title": f"{title}, {firm}",
                "dates": span_text(shape, start, end, newest),
                "years": [start, end],
                "duty": duty,
            }
        )
        year = start - 1
    return jobs


def draw_page(jobs: list[dict], place: str, heading: bool) -> tuple:
    """One page of jobs, and the lines as a reader should give them."""
    image, draw = ocr_columns.blank_page()
    font = ocr_cases.load_font(format_pdf.FONT_SIZE)
    left = ocr_cases.MARGIN
    body = ocr_columns.BESIDE if place == "left" else left
    lines = []
    row = 0
    if heading:
        ocr_columns.draw_lines(draw, ["EXPERIENCE"], left, 80)
        lines.append("EXPERIENCE")
        row = 2
    for job in jobs:
        top = 80 + ocr_columns.STEP * row
        title, dates = job["title"], job["dates"]
        first = f"{title}    {dates}" if place == "inline" else title
        ocr_columns.draw_lines(draw, [first, job["duty"]], body, top)
        if place == "left":
            ocr_columns.draw_lines(draw, [dates], left, top)
            lines += [f"{dates} {title}", job["duty"]]
        elif place == "right":
            right = image.width - ocr_cases.MARGIN
            draw.text(
                (right - draw.textlength(dates, font), top),
                dates,
                fill="black",
                font=font,
            )
            lines += [f"{title} {dates}", job["duty"]]
        else:
            # One space here: a wide gap in a text reads as two columns.
            lines += [f"{title} {dates}", job["duty"]]
        row += 3
    return image, "\n".join(lines)


def cases() -> list[dict]:
    """Every page of the study."""
    return [
        {
            "jobs": count,
            "place": place,
            "shape": shape,
            "heading": heading,
            "seed": seed,
        }
        for count, place, shape, heading, seed in product(
            JOBS, PLACES, SHAPES, HEADINGS, range(SEEDS)
        )
    ]


def png_of(case: dict) -> tuple[bytes, str, list[dict]]:
    """A case's page as the application draws it, its text and its jobs."""
    jobs = jobs_of(case["seed"], case["jobs"], case["shape"])
    image, text = draw_page(jobs, case["place"], case["heading"])
    (png,) = ocr.load_pages(ocr_columns.pdf_of([image]))
    return png, text, jobs


def read_page(reader: Callable[[bytes], str], case: dict) -> dict:
    """Read one page as the application does."""
    png, drawn, jobs = png_of(case)
    row = {**case, "drawn": drawn, "wanted": jobs}
    try:
        text, halved, column = ocr.read_page_image(reader, png)
        text, marked = ocr.checked_page(reader, png, text, column)
    except ocr.OcrError:
        return {**row, "got": None, "marked": True}
    return {**row, "got": text, "marked": marked or halved}


def read(reader: Callable[[bytes], str]) -> None:
    """Read every page and keep the texts."""
    WORK.mkdir(parents=True, exist_ok=True)
    rows = []
    todo = cases()
    started = time.monotonic()
    for done, case in enumerate(todo, 1):
        rows.append(read_page(reader, case))
        PAGES_PATH.write_text(json.dumps(rows), encoding="utf-8")
        progress.show("ocr dates", done, len(todo), started)


def plain(text: str) -> str:
    """A line with case, spaces and marks set aside."""
    return re.sub(r"\W", "", ocr.plain_word(text))


def fate(job: dict, text: str) -> str:
    """Whether a job's range is "with" its title, "away" or "lost".

    The range is the two years with only a mark and a month between them; it
    is with its job on the title's line or the line before or after it.
    """
    start, end = job["years"]
    last = "present" if "present" in job["dates"] else str(end)
    pattern = re.compile(
        rf"{start}\s*[-–—]\s*(?:[A-Za-z]{{3}}\.?\s+|\d\d/)?{last}",
        re.IGNORECASE,
    )
    lines = [line for line in text.splitlines() if line.strip()]
    holding = [n for n, line in enumerate(lines) if pattern.search(line)]
    if not holding:
        return "lost"
    title = plain(job["title"])
    near = [n for n, line in enumerate(lines) if title in plain(line)]
    if any(abs(n - at) <= 1 for n in holding for at in near):
        return "with"
    return "away"


def years(text: str) -> float:
    """The years the code counts in a text."""
    shown = experience.years_shown(text, TODAY)
    return shown.years if shown else 0.0


def tied(text: str, jobs: list[dict]) -> int:
    """Jobs the code finds with their own role and years.

    The role only: the count takes the word before a year for a month, so a
    firm's last word can be missing from a job's label.
    """
    found = experience.jobs_in(text, TODAY)
    return sum(
        any(
            plain(job["title"].split(",")[0]) in plain(one.label)
            and [one.start, one.end] == job["years"]
            for one in found
        )
        for job in jobs
    )


def judged(row: dict) -> dict:
    """What became of a page's ranges, and what that costs."""
    text = row["got"] or ""
    fates = [fate(job, text) for job in row["wanted"]]
    return {
        **row,
        "ranges": len(fates),
        "lost": fates.count("lost"),
        "away": fates.count("away"),
        "years_drawn": years(row["drawn"]),
        "years_got": years(text),
        "tied_drawn": tied(row["drawn"], row["wanted"]),
        "tied_got": tied(text, row["wanted"]),
    }


def table(rows: list[dict], by: str, values: tuple) -> list[str]:
    """One table of counts, a row for each place and value of `by`."""
    lines = [
        "",
        f"| Dates | {by} | Pages | Ranges | Lost | Away from the job | Pages "
        "with a loss | of those marked | Pages with fewer years | Jobs the "
        "count finds, drawn | read |",
        "|---|---|---|---|---|---|---|---|---|---|---|",
    ]
    for place, value in product(PLACES, values):
        mine = [r for r in rows if r["place"] == place and r[by] == value]
        losing = [r for r in mine if r["lost"]]
        lines.append(
            f"| {place} | {value} | {len(mine)} | "
            f"{sum(r['ranges'] for r in mine)} | "
            f"{sum(r['lost'] for r in mine)} | "
            f"{sum(r['away'] for r in mine)} | {len(losing)} | "
            f"{sum(r['marked'] for r in losing)} | "
            f"{sum(r['years_got'] < r['years_drawn'] for r in mine)} | "
            f"{sum(r['tied_drawn'] for r in mine)} | "
            f"{sum(r['tied_got'] for r in mine)} |"
        )
    return lines


def years_of_role(text: str, job: dict) -> float:
    """The years the code counts for a job's role in a text."""
    role = job["title"].split(",")[0]
    shown = experience.years_for(text, role, TODAY)
    return shown.years if shown else 0.0


def role_lines(rows: list[dict]) -> list[str]:
    """How the years of a job's own role compare with the drawn page."""
    lines = [
        "",
        "Years counted for a job's own role (`experience.years_for`):",
        "",
        "| Dates | Jobs | As drawn | Unknown | Fewer | More |",
        "|---|---|---|---|---|---|",
    ]
    for place in PLACES:
        mine = [
            (
                years_of_role(r["drawn"], job),
                years_of_role(r["got"] or "", job),
            )
            for r in rows
            if r["place"] == place
            for job in r["wanted"]
        ]
        lines.append(
            f"| {place} | {len(mine)} | {sum(a == b for a, b in mine)} | "
            f"{sum(b == 0 < a for a, b in mine)} | "
            f"{sum(0 < b < a for a, b in mine)} | "
            f"{sum(b > a for a, b in mine)} |"
        )
    return lines


def report(rows: list[dict]) -> str:
    """Write the counts; no text."""
    judged_rows = [judged(r) for r in rows]
    failed = sum(r["got"] is None for r in rows)
    lines = [
        "# OCR: the dates beside a job",
        "",
        "`eval/ocr_dates.py`, made-up pages read as the application reads "
        "them. The expectations and their outcome are in the module. "
        f"{len(rows)} pages, {failed} not read.",
    ]
    lines += table(judged_rows, "jobs", JOBS)
    lines += table(judged_rows, "shape", SHAPES)
    lines += table(judged_rows, "heading", HEADINGS)
    lines += role_lines(rows)
    lines += [
        "",
        "## A change tried and not added",
        "",
        "Closing the blank between a date and its line before the page is "
        "read brought every date to its job on the pages it was shaped on. "
        "On pages with a header it was not shaped on, 7 identity values were "
        "no longer found, 3 names became uncertain and 3 pages held fewer "
        "words, though the header itself was not touched. The application "
        "reads pages as drawn; the figures of the trial are in the module.",
        "",
        "## Limits",
        "",
        "- Dates at the right edge or in a column of their own are parted "
        "from their jobs, and the page is mostly not marked.",
        "- Made-up pages, one font, a clean render; each job has one duty "
        "line here (right edge dates were seen parted with long and several "
        "duty lines too, in a smaller trial that is not kept).",
        "- A date under a title, a ruled or shaded column and a real scan "
        "were not tried.",
        "",
    ]
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    """Read the pages or write the report."""
    cli = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    cli.add_argument("command", choices=("read", "report"))
    args = cli.parse_args(argv)
    if args.command == "read":
        read(ocr.recognise_page)
        ocr.unload_model()
        return 0
    text = report(json.loads(PAGES_PATH.read_text(encoding="utf-8")))
    REPORT_PATH.write_text(text, encoding="utf-8")
    print(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
