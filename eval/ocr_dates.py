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

A second form was then built (2026-12-02): the page is read as drawn and
that text is kept; a copy with the rows joined is read once more, only as a
guide, and only the ranges of dates are moved in the first text to the line
of their job, or added there when it lost them (`date_places.py`). `read`
now keeps both texts of every page (`first` as drawn, `got` with the
guide); `unseen` and `header` draw again the pages that the first form
failed on (pages its rule was not shaped on, headers not drawn before) and
`harm` the pages of the other layouts of `ocr_columns` that have a joined
copy, `skip` the pages of the skip study (`ocr_skip`, 50 of its 222
single column pages) that have one. Expectations, written on 2026-12-02
before any of them was run with the guide:

- left and right, 98 ranges in 100 or more come with their job, and no more
  than 2 jobs in 100 have no years for their role; inline pages get no guide
  and their text does not change;
- on every page of every set, the words of the text other than its ranges
  of dates are the same with the guide as without it (so no identity value
  is found less, none is newly left in the content, no name goes from
  guessed to uncertain, no duty line is lost or added and no part is
  written twice because of the guide);
- no range that was with its job without the guide is away or lost with it;
- on the pages with a city between title and dates, no fewer ranges come
  with their job than without the guide; no range goes to a row of the
  table;
- the guide's reading costs less time than the page's own reading (which
  reads the top twice).

Outcome (2026-12-02): every expectation held. Left and right, 744 of 744
ranges with their job and no job without years for its role; inline pages
got no guide. No word other than a date changed on any of 666 pages, once
the count was taken line by line (`experience.SPAN` reaches over a line
break and first showed 27 pages changed). No range left its job; city pages
17 of 18 both ways, no table row given a range. The guide took 3.5 to 5.3
seconds against 8.3 to 13.4 for the page. One harm was found and closed
before the result: on a page of three columns a study's range was put on a
wrapped duty line; a range now goes to no line that starts with a small
letter or a bullet, and `harm` was read again (none of the 920 other moves
went to such a line, so the other sets stand as read). Not met by the
guide: headers not drawn before rose from 36 to 88 of 120 ranges with their
job, a large name 8 and a form 12 of 24; the 50 pages of the skip study had
a guide and nothing to move.

Steps: `task eval-ocr-dates -- read` (432 pages, about an hour and a half),
`-- unseen`, `-- header` (about 15 minutes together), `-- harm` (about 40
minutes) and `-- skip` (about 10 minutes); each needs `task up` and the
GPU and prints a progress line for each page for `task follow`; `-- report`
writes
`eval/results/ocr_dates.md` (counts, no text).

What this does not do: try a real scan, a ruled or shaded column, another
font on the study pages, or dates under a title.
"""

import argparse
import json
import random
import re
import sys
import time
from collections import Counter
from collections.abc import Callable
from datetime import date
from itertools import product
from pathlib import Path

from PIL import ImageFont

from eval import (
    format_pdf,
    ocr_cases,
    ocr_columns,
    ocr_repeat,
    ocr_skip,
    progress,
)
from src.identity import detect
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
HARM_PATH = WORK / "harm.json"
SKIP_PATH = WORK / "skip.json"
# The layouts of `ocr_columns` looked at for harm, and its documents each.
OTHER = (*ocr_columns.LAYOUTS, "three")
OTHER_DOCUMENTS = 24
UNSEEN_PATH = WORK / "unseen.json"
HEADER_PATH = WORK / "header.json"
SERIF = "/usr/share/fonts/truetype/liberation/LiberationSerif-Regular.ttf"
HEADERS = ("centred", "two rows", "apart", "large name", "form")
HEADER_JOBS = (2, 4)
HEADER_SIZES = (20, 24)
# Another made-up person, with a link and a city.
OTHER_PERSON = (
    "Burak Ozdemir",
    "burak.ozdemir@example.net",
    "+90 532 000 44 55",
)
LINK = "linkedin.com/in/burak-ozdemir"
UNSEEN_FONT = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
KINDS = ("left", "right", "city", "table")
UNSEEN_JOBS = (1, 3, 5)
SIZES = (18, 26)
# Made-up contacts of the header.
PERSON = ("Selin Karaca", "selin.karaca@example.org", "+90 500 111 22 33")
CITIES = ("Ankara", "Bursa", "Konya", "Izmir", "Adana")
TABLE = (
    ("Python", "advanced", "6 projects"),
    ("SQL", "advanced", "9 projects"),
    ("Excel", "basic", "2 projects"),
    ("Linux", "good", "4 projects"),
    ("Git", "good", "5 projects"),
)
# The two texts kept of a page: as drawn, and with the guide.
WAYS = ("first", "got")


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


def app_read(reader: Callable[[bytes], str], png: bytes) -> dict:
    """Read one page as the application does, both texts kept.

    Returns:
        `first`, the page's text as drawn; `got`, the same with the guide;
        whether it is marked, whether it had a guide, how many ranges the
        guide moved and the seconds of each step.
    """
    started = time.monotonic()
    try:
        text, halved, column = ocr.read_page_image(reader, png)
        text, marked = ocr.checked_page(reader, png, text, column)
    except ocr.OcrError:
        return {"first": None, "got": None, "marked": True, "guided": False}
    middle = time.monotonic()
    got, moved = ocr.dates_placed(reader, png, text)
    return {
        "first": text,
        "got": got,
        "marked": marked or halved,
        "guided": ocr.joined_copy(png) is not None,
        "moved": moved,
        "seconds_first": middle - started,
        "seconds_guide": time.monotonic() - middle,
    }


def read_page(reader: Callable[[bytes], str], case: dict) -> dict:
    """Read one page of the study as the application does."""
    png, drawn, jobs = png_of(case)
    return {**case, "drawn": drawn, "wanted": jobs, **app_read(reader, png)}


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


def changed_pages() -> list[dict]:
    """The pages of the other layouts that have a joined copy."""
    found = []
    todo = list(product(OTHER, ocr_columns.documents()[:OTHER_DOCUMENTS]))
    started = time.monotonic()
    for done, (layout, (_, key, text)) in enumerate(todo, 1):
        for page in ocr_columns.pages_of(key, text, layout):
            if page["drawn"].strip() and ocr.joined_copy(page["png"]):
                found.append(page)
        progress.show("ocr dates drawing", done, len(todo), started)
    return found


def harm(reader: Callable[[bytes], str]) -> None:
    """Read every page of the other layouts that has a joined copy."""
    WORK.mkdir(parents=True, exist_ok=True)
    todo = changed_pages()
    rows = []
    started = time.monotonic()
    for done, page in enumerate(todo, 1):
        row = {name: page[name] for name in ("id", "layout", "page", "drawn")}
        rows.append({**row, **app_read(reader, page["png"])})
        HARM_PATH.write_text(json.dumps(rows), encoding="utf-8")
        progress.show("ocr dates harm", done, len(todo), started)


def skip_pages() -> list[dict]:
    """The pages of the skip study (`ocr_skip`) that have a joined copy."""
    found = []
    for long in (False, True):
        sources = ocr_skip.long_sources() if long else ocr_skip.sources()
        for (key, text), layout in product(sources, format_pdf.LAYOUTS):
            pngs = ocr.load_pages(format_pdf.make_pdf(text, layout))
            drawn = ocr_skip.drawn_pages(text, layout)
            for number, (png, lines) in enumerate(
                zip(pngs, drawn, strict=False), 1
            ):
                if ocr.joined_copy(png):
                    place = {"id": key, "layout": layout, "page": number}
                    found.append(
                        {**place, "long": long, "png": png}
                        | {"drawn": "\n".join(lines)}
                    )
    return found


def skip(reader: Callable[[bytes], str]) -> None:
    """Read the pages of the skip study that have a joined copy."""
    WORK.mkdir(parents=True, exist_ok=True)
    todo = skip_pages()
    rows = []
    started = time.monotonic()
    for done, page in enumerate(todo, 1):
        row = {k: v for k, v in page.items() if k != "png"}
        rows.append({**row, **app_read(reader, page["png"])})
        SKIP_PATH.write_text(json.dumps(rows), encoding="utf-8")
        progress.show("ocr dates skip", done, len(todo), started)


def unseen_page(kind: str, count: int, size: int) -> tuple:
    """A page the joining rule was not shaped on.

    Returns:
        The image, its lines as a reader should give them, and its jobs.
    """
    jobs = jobs_of(7, count, "years")
    image, draw = ocr_columns.blank_page()
    font = ImageFont.truetype(UNSEEN_FONT, size)
    step, left = round(size * 1.6), 110
    right = image.width - left
    body = left + round(size * 11) if kind == "left" else left
    lines = []
    top = 100
    name, mail, phone = PERSON
    for number, (first, second) in enumerate(((name, mail), ("", phone))):
        draw.text((left, top), first, fill="black", font=font)
        at = right - draw.textlength(second, font)
        draw.text((at, top), second, fill="black", font=font)
        lines.append(f"{first} {second}".strip() if number == 0 else second)
        top += step
    top += step * 2
    for number, job in enumerate(jobs):
        title, dates = job["title"], job["dates"]
        duty = f"{job['duty']} and wrote down each step for the others."
        parts = format_pdf.wrap(duty, 60)
        if kind == "left":
            draw.text((left, top), dates, fill="black", font=font)
            draw.text((body, top), title, fill="black", font=font)
            lines.append(f"{dates} {title}")
        elif kind == "table":
            lines.append(f"{title} {dates}")
            draw.text((left, top), lines[-1], fill="black", font=font)
        else:
            draw.text((left, top), title, fill="black", font=font)
            at = right - draw.textlength(dates, font)
            draw.text((at, top), dates, fill="black", font=font)
            city = CITIES[number % len(CITIES)] if kind == "city" else ""
            draw.text((image.width // 2 + 60, top), city, "black", font)
            lines.append(" ".join(x for x in (title, city, dates) if x))
        for part in parts:
            top += step
            draw.text((body, top), part, fill="black", font=font)
            lines.append(part)
        top += step * 2
    if kind == "table":
        for row in TABLE:
            for column, cell in enumerate(row):
                at = left + column * image.width // 3
                draw.text((at, top), cell, fill="black", font=font)
            lines.append(" ".join(row))
            top += step
    return image, "\n".join(lines), jobs


def unseen(reader: Callable[[bytes], str]) -> None:
    """Read the pages the joining rule was not shaped on."""
    WORK.mkdir(parents=True, exist_ok=True)
    todo = list(product(KINDS, UNSEEN_JOBS, SIZES))
    rows = []
    started = time.monotonic()
    for done, (kind, count, size) in enumerate(todo, 1):
        image, drawn, jobs = unseen_page(kind, count, size)
        (png,) = ocr.load_pages(ocr_columns.pdf_of([image]))
        row = {"kind": kind, "jobs": count, "size": size, "wanted": jobs}
        rows.append({**row, "drawn": drawn, **app_read(reader, png)})
        UNSEEN_PATH.write_text(json.dumps(rows), encoding="utf-8")
        progress.show("ocr dates unseen", done, len(todo), started)


def header_rows(kind: str, size: int) -> list[list[tuple]]:
    """The rows of a header: for each part its text, place and font size.

    The place is "left", "right", "centre" or a share of the width.
    """
    name, mail, phone = OTHER_PERSON
    big = round(size * 1.6)
    if kind == "centred":
        return [
            [(name, "centre", big)],
            [(f"{mail}  |  {phone}", "centre", size)],
        ]
    if kind == "two rows":
        return [
            [(name, "left", size), (phone, "right", size)],
            [(mail, "left", size), ("Izmir", "right", size)],
        ]
    if kind == "apart":
        return [
            [(name, "left", big)],
            [],
            [(mail, "left", size), (phone, "right", size)],
        ]
    if kind == "large name":
        return [
            [(name, "left", big), (mail, "right", size)],
            [(phone, "right", size)],
            [(LINK, "right", size)],
        ]
    return [
        [(name, "left", big)],
        [("E-mail", "left", size), (mail, 0.4, size)],
        [("Phone", "left", size), (phone, 0.4, size)],
    ]


def header_page(kind: str, place: str, count: int, size: int) -> tuple:
    """A first page with a header and jobs dated at one side.

    Returns:
        The image, its lines as a reader should give them, and its jobs.
    """
    jobs = jobs_of(11, count, "names")
    image, draw = ocr_columns.blank_page()
    margin = 100
    top = 90
    lines = []
    for parts in header_rows(kind, size):
        height = max((own for _, _, own in parts), default=size)
        for text, at, own in parts:
            font = ImageFont.truetype(SERIF, own)
            wide = draw.textlength(text, font)
            x = {
                "left": margin,
                "right": image.width - margin - wide,
                "centre": (image.width - wide) / 2,
            }.get(at, image.width * at if isinstance(at, float) else 0)
            draw.text((x, top), text, fill="black", font=font)
        lines.append(" ".join(text for text, _, _ in parts))
        top += round(height * 1.5)
    top += size * 3
    font = ImageFont.truetype(SERIF, size)
    step = round(size * 1.6)
    body = margin + size * 11 if place == "left" else margin
    draw.text((margin, top), "EXPERIENCE", fill="black", font=font)
    lines.append("EXPERIENCE")
    top += step * 2
    for job in jobs:
        title, dates = job["title"], job["dates"]
        draw.text((body, top), title, fill="black", font=font)
        x = margin
        if place == "right":
            x = image.width - margin - draw.textlength(dates, font)
        draw.text((x, top), dates, fill="black", font=font)
        lines.append(
            f"{dates} {title}" if place == "left" else f"{title} {dates}"
        )
        for part in format_pdf.wrap(job["duty"], 60):
            top += step
            draw.text((body, top), part, fill="black", font=font)
            lines.append(part)
        top += step * 2
    return image, "\n".join(lines), jobs


def header(reader: Callable[[bytes], str]) -> None:
    """Read the header pages."""
    WORK.mkdir(parents=True, exist_ok=True)
    todo = list(product(HEADERS, ("left", "right"), HEADER_JOBS, HEADER_SIZES))
    rows = []
    started = time.monotonic()
    for done, (kind, place, count, size) in enumerate(todo, 1):
        image, drawn, jobs = header_page(kind, place, count, size)
        (png,) = ocr.load_pages(ocr_columns.pdf_of([image]))
        row = {"kind": kind, "place": place, "jobs": count, "size": size}
        row |= {"wanted": jobs, "drawn": drawn}
        rows.append({**row, **app_read(reader, png)})
        HEADER_PATH.write_text(json.dumps(rows), encoding="utf-8")
        progress.show("ocr dates header", done, len(todo), started)


def identity_of(text: str, person: tuple[str, str, str]) -> dict:
    """What the separation makes of a reading of a page with a header.

    Returns:
        The values it found, those left in the content with and without the
        three typed, and the name's status.
    """
    name, mail, phone = person
    known = detect.Known(name, mail, phone)
    guessed = detect.separate(text)
    typed = detect.separate(text, known)
    digits = re.sub(r"\D", "", phone)[-10:]
    record = guessed.identity
    found = {
        "name": (record.name or "").casefold() == name.casefold(),
        "e-mail": mail in record.emails,
        "phone": any(digits in re.sub(r"\D", "", p) for p in record.phones),
    }
    return {
        "found": [kind for kind, hit in found.items() if hit],
        "left": sorted(detect.leftover(guessed.content, known)),
        "left typed": sorted(detect.leftover(typed.content, known)),
        "status": guessed.status,
    }


def other_words(text: str) -> Counter:
    """The words of a text other than its ranges of dates.

    Line by line: `experience.SPAN` reaches over a line break, and an open
    end over a blank line took the next range's first year (2026-12-02).
    """
    without = "\n".join(
        experience.SPAN.sub(" ", line) for line in text.splitlines()
    )
    plain_text = ocr.plain_word(without)
    return Counter(re.findall(r"\w+", plain_text))


def words_changed(row: dict) -> bool:
    """Tell whether the guide changed a word that is no date."""
    if row["first"] is None:
        return False
    return other_words(row["first"]) != other_words(row["got"])


def worse(row: dict) -> int:
    """Ranges with their job as drawn that the guide took away."""
    if row["first"] is None:
        return 0
    return sum(
        fate(job, row["first"]) == "with" and fate(job, row["got"]) != "with"
        for job in row["wanted"]
    )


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


def judged(row: dict, way: str = "got") -> dict:
    """What became of a page's ranges in one of its texts, and the cost."""
    text = row[way] or ""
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


def role_lines(rows: list[dict], way: str = "got") -> list[str]:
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
                years_of_role(r[way] or "", job),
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


def page_lines(title: str, rows: list[dict], way: str) -> list[str]:
    """The tables of one of the two texts of the study pages."""
    judged_rows = [judged(r, way) for r in rows]
    lines = ["", f"## {title}"]
    lines += table(judged_rows, "jobs", JOBS)
    lines += table(judged_rows, "shape", SHAPES)
    lines += table(judged_rows, "heading", HEADINGS)
    return lines + role_lines(rows, way)


def with_job(rows: list[dict], way: str) -> int:
    """Ranges that came out with their job in one of the texts."""
    return sum(
        fate(job, r[way] or "") == "with" for r in rows for job in r["wanted"]
    )


def guard_lines(sets: dict[str, list[dict]]) -> list[str]:
    """What the guide changed besides dates, in every set read."""
    lines = [
        "",
        "## What the guide changed besides dates",
        "",
        "| Set | Pages | Not read | With a guide | Ranges moved or added "
        "| Pages with another word | Ranges taken from their job | Seconds "
        "of the page, of its guide (guided pages) |",
        "|---|---|---|---|---|---|---|---|",
    ]
    for name, rows in sets.items():
        guided = [r for r in rows if r.get("guided")]
        first = sum(r["seconds_first"] for r in guided)
        guide = sum(r["seconds_guide"] for r in guided)
        each = (
            f"{first / len(guided):.1f}, {guide / len(guided):.1f}"
            if guided
            else "-"
        )
        lines.append(
            f"| {name} | {len(rows)} | "
            f"{sum(r['first'] is None for r in rows)} | {len(guided)} | "
            f"{sum(r.get('moved', 0) for r in rows)} | "
            f"{sum(map(words_changed, rows))} | "
            f"{sum(worse(r) for r in rows if 'wanted' in r)} | {each} |"
        )
    return lines


def unseen_lines(rows: list[dict]) -> list[str]:
    """The table of the pages the joining rule was not shaped on."""
    lines = [
        "",
        "## Pages the joining rule was not shaped on",
        "",
        "As drawn, then with the guide.",
        "",
        "| Kind | Pages | Ranges | With their job | Header values found "
        "| Table rows given a range |",
        "|---|---|---|---|---|---|",
    ]
    for kind in KINDS:
        mine = [r for r in rows if r["kind"] == kind]
        found = [
            sum(len(identity_of(r[way] or "", PERSON)["found"]) for r in mine)
            for way in WAYS
        ]
        table_rows = sum(
            bool(experience.SPAN.search(line))
            for r in mine
            for line in (r["got"] or "").splitlines()
            if any(cell[0] in line for cell in TABLE)
        )
        lines.append(
            f"| {kind} | {len(mine)} | "
            f"{sum(len(r['wanted']) for r in mine)} | "
            f"{with_job(mine, 'first')} to {with_job(mine, 'got')} | "
            f"{found[0]} to {found[1]} | {table_rows} |"
        )
    return lines


def header_lines(rows: list[dict]) -> list[str]:
    """The table of the header pages, as drawn and with the guide."""
    lines = [
        "",
        "## Headers not drawn before",
        "",
        "As drawn, then with the guide.",
        "",
        "| Header | Pages | Values found | Found as drawn, not with the guide "
        "| Newly left in the content | Left with the three typed | Guessed "
        "to uncertain | Ranges | With their job |",
        "|---|---|---|---|---|---|---|---|---|",
    ]
    for kind in HEADERS:
        mine = [r for r in rows if r["kind"] == kind]
        both = [
            (
                identity_of(r["first"] or "", OTHER_PERSON),
                identity_of(r["got"] or "", OTHER_PERSON),
            )
            for r in mine
        ]
        doubted = sum(
            (b["status"], a["status"]) == ("guessed", "uncertain")
            for b, a in both
        )
        lines.append(
            f"| {kind} | {len(mine)} | "
            f"{sum(len(b['found']) for b, _ in both)} to "
            f"{sum(len(a['found']) for _, a in both)} | "
            f"{sum(len(set(b['found']) - set(a['found'])) for b, a in both)} "
            f"| {sum(len(set(a['left']) - set(b['left'])) for b, a in both)} "
            f"| {sum(len(a['left typed']) for _, a in both)} | "
            f"{doubted} | {sum(len(r['wanted']) for r in mine)} | "
            f"{with_job(mine, 'first')} to {with_job(mine, 'got')} |"
        )
    return lines


def harm_lines(rows: list[dict]) -> list[str]:
    """The table of the other layouts, as drawn and with the guide."""
    lines = [
        "",
        "## Other layouts: the pages with a joined copy",
        "",
        "| Layout | Pages | Ranges moved or added | Part twice | Pages "
        "losing a duty line | with a duty line added | with fewer words | "
        "with words in worse order |",
        "|---|---|---|---|---|---|---|---|",
    ]
    for layout in OTHER:
        mine = [
            r for r in rows if r["layout"] == layout and r["first"] is not None
        ]
        pairs = [
            (
                ocr_columns.duty_lines(r["drawn"], r["first"]),
                ocr_columns.duty_lines(r["drawn"], r["got"]),
            )
            for r in mine
        ]
        twice = [
            ocr_repeat.counted(r["drawn"], r["got"])["again"]
            >= ocr_repeat.WRITTEN_AGAIN
            > ocr_repeat.counted(r["drawn"], r["first"])["again"]
            for r in mine
        ]
        held = [
            ocr_columns.words_held(r["drawn"], r["got"])
            < ocr_columns.words_held(r["drawn"], r["first"])
            for r in mine
        ]
        order = [
            ocr_skip.in_order(r["drawn"], r["got"])
            < ocr_skip.in_order(r["drawn"], r["first"]) - 0.005
            for r in mine
        ]
        lines.append(
            f"| {layout} | {len(mine)} | "
            f"{sum(r.get('moved', 0) for r in mine)} | {sum(twice)} | "
            f"{sum(a[1] > b[1] for b, a in pairs)} | "
            f"{sum(a[0] > b[0] for b, a in pairs)} | {sum(held)} | "
            f"{sum(order)} |"
        )
    return lines


def skip_lines(rows: list[dict]) -> list[str]:
    """The table of the skip study's pages that have a joined copy."""
    read = [r for r in rows if r["first"] is not None]
    more = sum(
        len(ocr.lines_missing(r["drawn"].splitlines(), r["got"]))
        > len(ocr.lines_missing(r["drawn"].splitlines(), r["first"]))
        for r in read
    )
    return [
        "",
        "## Pages of the skip study with a joined copy",
        "",
        "| Pages | Ranges moved or added | Pages missing more drawn lines "
        "with the guide |",
        "|---|---|---|",
        f"| {len(rows)} | {sum(r.get('moved', 0) for r in rows)} | {more} |",
    ]


def report(
    rows: list[dict],
    others: list[dict] | None = None,
    new_pages: list[dict] | None = None,
    headers: list[dict] | None = None,
    skipped: list[dict] | None = None,
) -> str:
    """Write the counts; no text."""
    failed = sum(r["got"] is None for r in rows)
    lines = [
        "# OCR: the dates beside a job",
        "",
        "`eval/ocr_dates.py`, made-up pages read as the application reads "
        "them. The expectations and their outcome are in the module. "
        f"{len(rows)} pages, {failed} not read.",
    ]
    lines += page_lines("The page as drawn, no guide", rows, "first")
    lines += page_lines(
        "With the guide (as the application reads)", rows, "got"
    )
    sets = {"study": rows}
    if new_pages:
        lines += unseen_lines(new_pages)
        sets["not shaped on"] = new_pages
    if headers:
        lines += header_lines(headers)
        sets["headers"] = headers
    if others:
        lines += harm_lines(others)
        sets["other layouts"] = others
    if skipped:
        lines += skip_lines(skipped)
        sets["skip study"] = skipped
    lines += guard_lines(sets)
    lines += [
        "",
        "## A change tried and not added",
        "",
        "Closing the blank between a date and its line before the page is "
        "read, and reading that page in place of the one drawn, brought every "
        "date to its job on the pages it was shaped on. On pages with a "
        "header it was not shaped on, 7 identity values were no longer found, "
        "3 names became uncertain and 3 pages held fewer words, though the "
        "header itself was not touched (2026-12-01). The joined copy is now "
        "read only as a guide to where the dates go.",
        "",
        "## Limits",
        "",
        "- Made-up pages, a clean render; each job of the study pages has "
        "one duty line, the unseen and header pages two.",
        "- A date under a title, a ruled or shaded column and a real scan "
        "were not tried.",
        "- Each page with parted rows costs one more reading, also when "
        "nothing moves.",
        "- A range is not put on a line that starts with a small letter or "
        "a bullet; a job's title that does is left without its range.",
        "",
    ]
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    """Read the pages of one set, or write the report."""
    cli = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    cli.add_argument(
        "command",
        choices=("read", "unseen", "header", "harm", "skip", "report"),
    )
    args = cli.parse_args(argv)
    steps = {
        "read": read,
        "unseen": unseen,
        "header": header,
        "harm": harm,
        "skip": skip,
    }
    if args.command in steps:
        steps[args.command](ocr.recognise_page)
        ocr.unload_model()
        return 0
    others, new_pages, headers, skipped = [
        json.loads(path.read_text("utf-8")) if path.exists() else None
        for path in (HARM_PATH, UNSEEN_PATH, HEADER_PATH, SKIP_PATH)
    ]
    rows = json.loads(PAGES_PATH.read_text(encoding="utf-8"))
    text = report(rows, others, new_pages, headers, skipped)
    REPORT_PATH.write_text(text, encoding="utf-8")
    print(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
