"""Is a whole job left out of a page with a side column, and is it seen.

Found on 2026-11-29: on pages with a narrow side column the OCR model went
past a whole job (its line with the years and its duty lines) with no error,
the second look at the page's top saw nothing and the CV was not marked: 3 of
32 made-up CVs, with the committed code as well. This module draws the first
page of made-up CVs of one person (`ocr_repeat.one_person`, no duty line
twice) with and without a side column and reads each as the application does.

Layouts: no side column (the control), a column at the left or the right, a
wider one at the left, and a long one at either side that runs further down.
Drawn and looked at before any reading: the application cuts none of these
pages into columns, the long ones included, so every page with a column is
read whole and its column once more.

Expectations, written on 2026-11-29 before the first run, knowing the 3 of
32:

- no page without a side column loses a job;
- with a short side column at the left or the right, 3 pages in 100 or more
  lose a job;
- no page that loses a job is marked "read in part";
- a page the application reads by columns loses no job (no layout here turned
  out to be read by columns, so this one is not tried).

The first run, on CVs with no duty line twice, lost no job on any page: the
second expectation failed. The known losses were on CVs whose duty lines
come back from job to job, as people write them, so those were added
(`read --kind recur`). Expectations for them, written on 2026-11-29 before
that run: no page without a side column loses a job; 3 pages in 100 or more
with a column do; none of them is marked.

Then the application got a second reading of such a page in halves, taken
when it holds `config.OCR_HALVES_GAIN` words more. The threshold was chosen
on 8 pages that lost something and 40 that lost nothing, so `confirm` tries
it on CVs never read before (other seeds, duty lines recurring), each page
read both ways: as the application did before and as it does now.
Expectations, written on 2026-11-29 before that run:

- no page loses a job as the application reads it now;
- a page that lost 3 duty lines or more before holds them all now;
- no page holds fewer duty lines now than before;
- of the pages that lost no duty line before, fewer than 3 in 100 are marked
  because of the halves.

`impact` takes the pages of `confirm` that lost a duty line before and holds
three texts of each against another: the page as drawn, the reading before
and the reading now. For each of the ten things a duty line is about it
counts the years the application finds and judges a requirement of three
years (`ocr_impact`). Expectations, written on 2026-11-29 before it was run:
the years and judgements move away from the drawn page's in fewer cases now
than before.

A job is lost when its line with the years (no two alike on a page) is not
in the text and the text also lacks at least half as many duty lines as the
jobs without their line had, counted by how often each stands.

Steps: `task eval-ocr-jobs -- read` and `-- read --kind recur` (each needs
`task up` and the GPU, about 50 minutes; progress lines for `task follow`),
`-- confirm` (about
an hour), `-- impact` (a few minutes), then `-- report` writes
`eval/results/ocr_jobs.md` (counts and ids, no text).

What this does not do: say how often it happens to real scans (clean render,
one font), or read the pages after the first.
"""

import argparse
import json
import re
import sys
import time
from collections import Counter
from collections.abc import Callable
from datetime import date
from pathlib import Path

from PIL import Image

from eval import (
    format_pdf,
    ocr_cases,
    ocr_columns,
    ocr_impact,
    ocr_repeat,
    ocr_skip,
    progress,
)
from src.knowledge import experience, ocr, requirement_match

HERE = Path(__file__).parent
WORK = HERE.parent / "data" / "ocr-jobs"
PAGES_PATH = WORK / "pages.json"
CONFIRM_PATH = WORK / "confirm.json"
IMPACT_PATH = WORK / "impact.json"
FORMS = ("drawn", "before", "now")
# Seeds no page of which was read before the threshold was chosen.
HELD_OUT = range(24, 72)
SIDE_LAYOUTS = ("left", "right", "left long", "right long")
REPORT_PATH = HERE / "results" / "ocr_jobs.md"

PEOPLE = 24
# Duty lines all different, or coming back from job to job.
KINDS = ("differ", "recur")
# The day "present" means, so a later run counts the same.
TODAY = date(2026, 11, 29)
SHORT_SIDE = (
    "Deniz Arslan",
    "",
    "CONTACT",
    "deniz.arslan",
    "@example.com",
    "+90 500 000",
    "00 00",
    "Izmir",
    "",
    "SKILLS",
    "SQL",
    "Excel",
    "Reporting",
    "Linux",
    "",
    "EDUCATION",
    "BSc, Lakeside",
    "University",
    "",
    "LANGUAGES",
    "English",
    "Turkish",
)
LONG_SIDE = (
    *SHORT_SIDE,
    "",
    "CERTIFICATES",
    "Cloud practice",
    "Data handling",
    "Project basics",
    "",
    "TOOLS",
    "Docker",
    "Grafana",
    "Jira",
    "Power BI",
    "Terraform",
    "",
    "INTERESTS",
    "Chess",
    "Cycling",
    "Photography",
    "",
    "VOLUNTEERING",
    "Code club",
    "Food bank",
)
# Layout: where the column stands, its lines and its width in characters.
LAYOUTS: dict[str, tuple[str, tuple[str, ...], int]] = {
    "none": ("", (), 0),
    "left": ("left", SHORT_SIDE, 18),
    "right": ("right", SHORT_SIDE, 18),
    "left wide": ("left", SHORT_SIDE, 24),
    "left long": ("left", LONG_SIDE, 18),
    "right long": ("right", LONG_SIDE, 18),
}
RIGHT_LEFT = 940
GAP = 100
HEADER = re.compile(r"\d{4} - \d{4}\s*$")


def draw(text: str, layout: str) -> tuple[Image.Image, list[str]]:
    """The first page of a CV in a layout, and the main lines drawn."""
    place, side, width = LAYOUTS[layout]
    main = format_pdf.wrap(text, ocr_columns.MAIN_WIDTH)
    main = main[: format_pdf.page_lines("single")]
    image, canvas = ocr_columns.blank_page()
    left = ocr_cases.MARGIN
    if place == "left":
        left = ocr_columns.MAIN_LEFT + (width - 18) * (GAP // 6)
    column = [line[:width] for line in side]
    if column:
        at = RIGHT_LEFT if place == "right" else ocr_cases.MARGIN
        ocr_columns.draw_lines(canvas, column, at, 80)
    ocr_columns.draw_lines(canvas, main, left, 80)
    return image, main


def jobs_of(lines: list[str]) -> list[tuple[str, list[str]]]:
    """Each job drawn: its line with the years and its duty lines."""
    found: list[tuple[str, list[str]]] = []
    inside = False
    for line in lines:
        if HEADER.search(line) and not line.startswith("BSc"):
            found.append((line, []))
            inside = True
        elif inside and line.startswith("- "):
            found[-1][1].append(line)
        elif not line.strip():
            inside = False
    return found


def joined(text: str) -> str:
    """The words of a text between spaces, so a line is found as a whole."""
    return f" {' '.join(ocr_skip.tokens(text))} "


def judged(drawn: list[str], got: str) -> dict:
    """What a page's text lacks of the jobs drawn, and the years it shows."""
    held = joined(got)
    jobs = jobs_of(drawn)
    # How often each duty line is drawn against how often it was read.
    want = Counter(joined(line) for _, duties in jobs for line in duties)
    short = sum(max(n - held.count(line), 0) for line, n in want.items())
    gone = [duties for header, duties in jobs if joined(header) not in held]
    theirs = sum(len(duties) for duties in gone)
    lost = len(gone) if gone and short * 2 >= theirs else 0
    years = [
        experience.years_shown(text, TODAY) for text in ("\n".join(drawn), got)
    ]
    return {
        "jobs": len(jobs),
        "jobs_lost": lost,
        "duties_lost": short,
        "headers_lost": len(gone),
        "years_drawn": years[0].years if years[0] else 0.0,
        "years_read": years[1].years if years[1] else 0.0,
    }


def read_page(reader: Callable[[bytes], str], png: bytes) -> dict:
    """A page as the application reads it; no text when it gives up."""
    pieces = len(ocr.column_pieces(png))
    narrow = pieces == 1 and ocr.narrow_column(png) is not None
    row = {"pieces": pieces, "narrow": narrow}
    try:
        text, halved, column = ocr.read_page_image(reader, png)
        text, marked = ocr.checked_page(reader, png, text, column)
    except ocr.OcrError:
        return {**row, "text": None, "marked": True, "added": False}
    return {
        **row,
        "text": text,
        "marked": marked or halved,
        "added": bool(column),
    }


def read(reader: Callable[[bytes], str], kind: str) -> list[dict]:
    """Draw every CV of a kind in every layout and read its first page.

    The rows of the other kind, from an earlier run, are kept.
    """
    WORK.mkdir(parents=True, exist_ok=True)
    todo = [(seed, layout) for seed in range(PEOPLE) for layout in LAYOUTS]
    rows = []
    if PAGES_PATH.exists():
        earlier = json.loads(PAGES_PATH.read_text(encoding="utf-8"))
        rows = [r for r in earlier if not r["id"].startswith(kind)]
    started = time.monotonic()
    for done, (seed, layout) in enumerate(todo, 1):
        text = ocr_repeat.one_person(seed, recur=kind == "recur")
        image, drawn = draw(text, layout)
        png = ocr.load_pages(ocr_columns.pdf_of([image]))[0]
        row = {"id": f"{kind}-{seed + 1:02d}", "layout": layout}
        rows.append({**row, "drawn": drawn, **read_page(reader, png)})
        PAGES_PATH.write_text(json.dumps(rows), encoding="utf-8")
        progress.show("ocr jobs", done, len(todo), started)
    return rows


class Remembered:
    """A reader that asks the model once for the same image."""

    def __init__(self, reader: Callable[[bytes], str]) -> None:
        """Keep the reader and start with nothing asked."""
        self.reader = reader
        self.answers: dict[bytes, str] = {}
        self.asked: dict[bytes, float] = {}

    def __call__(self, png: bytes) -> str:
        """The kept answer for an image, or the model's, timed."""
        if png not in self.answers:
            started = time.monotonic()
            self.answers[png] = self.reader(png)
            self.asked[png] = time.monotonic() - started
        return self.answers[png]


def before_reading(reader: Callable[[bytes], str], png: bytes) -> dict:
    """The page as the application read it before the halves."""
    text, halved = ocr.read_whole_or_halved(reader, png)
    added = ""
    side = ocr.narrow_column(png)
    if side is not None:
        column, cut = ocr.read_whole_or_halved(reader, side)
        text, added = ocr.with_the_column(text, column)
        halved = halved or cut
    text, marked = ocr.checked_page(reader, png, text, added)
    return {"text": text, "marked": marked or halved}


def both_ways(reader: Callable[[bytes], str], png: bytes) -> dict:
    """A page read as before and as now, with the seconds each took."""
    kept = Remembered(reader)
    try:
        before = before_reading(kept, png)
        old = set(kept.asked)
        now = read_page(kept, png)
    except ocr.OcrError:
        return {"before": None, "now": None}
    return {
        "before": before,
        "now": {"text": now["text"], "marked": now["marked"]},
        "seconds": sum(kept.asked[k] for k in old),
        "more seconds": sum(v for k, v in kept.asked.items() if k not in old),
    }


def confirm(reader: Callable[[bytes], str]) -> list[dict]:
    """Read pages never read before, both ways."""
    WORK.mkdir(parents=True, exist_ok=True)
    todo = [(seed, layout) for seed in HELD_OUT for layout in SIDE_LAYOUTS]
    rows = []
    started = time.monotonic()
    for done, (seed, layout) in enumerate(todo, 1):
        text = ocr_repeat.one_person(seed, recur=True)
        image, drawn = draw(text, layout)
        png = ocr.load_pages(ocr_columns.pdf_of([image]))[0]
        row = {"id": f"recur-{seed + 1:02d}", "layout": layout}
        rows.append({**row, "drawn": drawn, **both_ways(reader, png)})
        CONFIRM_PATH.write_text(json.dumps(rows), encoding="utf-8")
        progress.show("ocr jobs confirm", done, len(todo), started)
    return rows


def other_years(counts: dict) -> bool:
    """Tell whether the text shows other years than the page."""
    return counts["years_drawn"] != counts["years_read"]


def confirm_lines(rows: list[dict]) -> list[str]:
    """The table of the pages read as before and as now."""
    got = [
        (r, {w: judged(r["drawn"], r[w]["text"]) for w in ("before", "now")})
        for r in rows
        if r["now"] and r["now"]["text"] is not None
    ]
    lines = [
        "",
        "## With the second reading, on CVs never read before",
        "",
        f"{len(rows)} pages, {len(rows) - len(got)} unanswered.",
        "",
        "| Way | Jobs lost (pages) | Duty lines lost (pages) | Pages marked "
        "| Pages with other years |",
        "|---|---|---|---|---|",
    ]
    for way in ("before", "now"):
        lines.append(
            f"| {way} | {sum(j[way]['jobs_lost'] for _, j in got)} "
            f"({sum(j[way]['jobs_lost'] > 0 for _, j in got)}) | "
            f"{sum(j[way]['duties_lost'] for _, j in got)} "
            f"({sum(j[way]['duties_lost'] > 0 for _, j in got)}) | "
            f"{sum(r[way]['marked'] for r, _ in got)} | "
            f"{sum(other_years(j[way]) for _, j in got)} |"
        )
    worse = sum(
        j["now"]["duties_lost"] > j["before"]["duties_lost"] for _, j in got
    )
    whole = [(r, j) for r, j in got if not j["before"]["duties_lost"]]
    new_marks = sum(
        r["now"]["marked"] and not r["before"]["marked"] for r, _ in whole
    )
    heavy = [(r, j) for r, j in got if j["before"]["duties_lost"] >= 3]
    healed = sum(not j["now"]["duties_lost"] for _, j in heavy)
    seconds = sum(r.get("seconds", 0) for r, _ in got) / max(len(got), 1)
    more = sum(r.get("more seconds", 0) for r, _ in got) / max(len(got), 1)
    lines += [
        "",
        f"Pages with fewer duty lines now than before: {worse}. Pages that "
        f"lost 3 or more before and hold all now: {healed} of {len(heavy)}. "
        f"Newly marked among the {len(whole)} that lost no duty line before: "
        f"{new_marks}. Model seconds a page: {seconds:.1f} before, "
        f"{more:.1f} more now.",
    ]
    return lines


def impact(judge: Callable) -> list[dict]:
    """Years and judgements of the pages that lost a duty line before."""
    rows = json.loads(CONFIRM_PATH.read_text(encoding="utf-8"))
    todo = [
        r
        for r in rows
        if r["now"] and judged(r["drawn"], r["before"]["text"])["duties_lost"]
    ]
    out = []
    started = time.monotonic()
    for done, row in enumerate(todo, 1):
        texts = {
            "drawn": "\n".join(row["drawn"]),
            "before": row["before"]["text"],
            "now": row["now"]["text"],
        }
        item = {"id": row["id"], "layout": row["layout"]}
        for form, text in texts.items():
            result = judge(ocr_impact.requirements(), text)
            item[form] = {
                "years": [
                    ocr_impact.years(text, thing)
                    for thing in ocr_repeat.THINGS
                ],
                "status": [str(j.status) for j in result.judgements],
            }
        out.append(item)
        IMPACT_PATH.write_text(json.dumps(out), encoding="utf-8")
        progress.show("ocr jobs impact", done, len(todo), started)
    return out


def impact_lines(rows: list[dict]) -> list[str]:
    """How often each reading moves from what the drawn page gets."""
    lines = [
        "",
        "## What a lost line did to years and judgements",
        "",
        f"The {len(rows)} pages that lost a duty line before; "
        f"{len(ocr_repeat.THINGS)} requirements a page, each held against "
        "the drawn page.",
        "",
        "| Reading | Cases | Years of a thing changed | Judgement changed "
        "| from met |",
        "|---|---|---|---|---|",
    ]
    for way in FORMS[1:]:
        years = [
            (a, b)
            for r in rows
            for a, b in zip(r["drawn"]["years"], r[way]["years"], strict=True)
        ]
        status = [
            (a, b)
            for r in rows
            for a, b in zip(
                r["drawn"]["status"], r[way]["status"], strict=True
            )
        ]
        lines.append(
            f"| {way} | {len(status)} | {sum(a != b for a, b in years)} | "
            f"{sum(a != b for a, b in status)} | "
            f"{sum(a != b and a == 'met' for a, b in status)} |"
        )
    return lines


def report(rows: list[dict]) -> str:
    """Write the counts by layout; ids only, no text."""
    lines = [
        "# OCR: whole jobs left out of a page with a side column",
        "",
        "The first table was read before the second reading in halves was "
        "added to the application.",
        "",
        "`eval/ocr_jobs.py`, first pages of made-up CVs. The expectations "
        "are in the module and were written before the first run.",
        "",
        "| Duty lines | Layout | Pages | Read by columns | Column read by "
        "itself and added | Unanswered | Jobs drawn | Jobs lost (pages) | "
        "Of those pages marked | Duty lines lost (pages) | Pages with other "
        "years |",
        "|---|---|---|---|---|---|---|---|---|---|---|",
    ]
    ids = []
    for kind, layout in [(k, lay) for k in KINDS for lay in LAYOUTS]:
        mine = [
            r
            for r in rows
            if r["layout"] == layout and r["id"].startswith(kind)
        ]
        if not mine:
            continue
        got = [
            (r, judged(r["drawn"], r["text"]))
            for r in mine
            if r["text"] is not None
        ]
        lost = [(r, j) for r, j in got if j["jobs_lost"]]
        lines.append(
            f"| {kind} | {layout} | {len(mine)} | "
            f"{sum(r['pieces'] > 1 for r in mine)} | "
            f"{sum(r['added'] for r, _ in got)} | {len(mine) - len(got)} | "
            f"{sum(j['jobs'] for _, j in got)} | "
            f"{sum(j['jobs_lost'] for _, j in got)} ({len(lost)}) | "
            f"{sum(r['marked'] for r, _ in lost)} | "
            f"{sum(j['duties_lost'] for _, j in got)} "
            f"({sum(j['duties_lost'] > 0 for _, j in got)}) | "
            f"{sum(j['years_drawn'] != j['years_read'] for _, j in got)} |"
        )
        ids += [
            f"- {r['id']}, {layout}: {j['jobs_lost']} of {j['jobs']} jobs, "
            f"years {j['years_drawn']:g} drawn, {j['years_read']:g} read"
            for r, j in lost
        ]
    lines += ["", "## Pages that lost a job", "", *(ids or ["- none"])]
    if CONFIRM_PATH.exists():
        lines += confirm_lines(json.loads(CONFIRM_PATH.read_text("utf-8")))
    if IMPACT_PATH.exists():
        lines += impact_lines(json.loads(IMPACT_PATH.read_text("utf-8")))
    lines += [
        "",
        "## Limits",
        "",
        "- Made-up CVs, one font, a clean render; first pages only.",
        "",
    ]
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    """Read the pages or write the report."""
    cli = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    cli.add_argument(
        "command", choices=("read", "confirm", "impact", "report")
    )
    cli.add_argument("--kind", choices=KINDS, default=KINDS[0])
    args = cli.parse_args(argv)
    if args.command == "read":
        read(ocr.recognise_page, args.kind)
        ocr.unload_model()
        return 0
    if args.command == "confirm":
        confirm(ocr.recognise_page)
        ocr.unload_model()
        return 0
    if args.command == "impact":
        impact(requirement_match.judge_each)
        return 0
    text = report(json.loads(PAGES_PATH.read_text(encoding="utf-8")))
    REPORT_PATH.write_text(text, encoding="utf-8")
    print(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
