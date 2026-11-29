"""Does reading the two columns of a page apart help, and when is it safe.

`src/knowledge/page_columns.py` finds the columns. This module tries it on
layouts drawn from made-up long CVs of one person (`ocr_repeat.one_person`):

- one column, and two equal columns from the top (as before);
- "headed": a name, contacts and a summary across the page, two columns under
  them;
- "sidebar": a narrow column of contacts, skills and studies beside the wide
  one with the jobs;
- "dated": one column with the dates of each job at the right edge, which
  must not be taken for a column;
- "timeline" and "labels": the dates, or a word naming the row, in a column of
  their own beside the rows they belong to; they must not be cut off either.

Expectations, written on 2026-11-28 before the rule or the reading was run on
any of them:

- columns are found on 95 in 100 or more of the pages that have two (two
  equal columns, and the first page of headed and sidebar), and on no page of
  one column, dated ones included;
- read by columns, no page holds a part twice, fewer than 5 pages in 100 gain
  or lose a duty line, every page is answered, and no page holds clearly
  fewer of its words than read whole.

Then the application was changed to read by columns, and `marks` measures what
it does with a page: the reading and the second look at its top together.
Expectations, written on 2026-11-28 before it was run, on one page CVs in two
columns and on the headed and sidebar ones: a page whose text lacked nothing
is marked "read in part" in fewer than 2 cases in 100; the second look writes
nothing twice and makes no page's word order worse; no page holds a part
twice.

On 2026-11-29 a column of dates or labels beside its rows ("timeline",
"labels") was found to be taken for a column, which would read every date
away from its job. The rule now asks a quarter of the ink on each side and
is applied again in every piece. Expectations, written before it was run on
the layouts: no page of one column is cut, the two new ones included; two
equal columns and headed pages are found as before (95 in 100); sidebar pages
are no longer cut; three columns come out as three.

Read whole, sidebar pages lost the whole sidebar, so the application now
reads a narrow column once more and adds it when the page's text lacks half of
its lines or more. Expectations, written on 2026-11-29 before it was run on
sidebar, timeline and labels pages: no line of a sidebar is missing from 95 in
100 sidebar first pages or more; on timeline and labels pages nothing is added
(no part twice, no duty line added or lost, the dates stay with their rows);
single and dated pages have no narrow column to read.

Three columns were added on 2026-11-29 (`three`): rare among CVs and never
tried. The same pages are read whole, with one cut, and as the application
reads them (cut again in every piece that holds columns; when this was
written it cut once). Expectations, written before the first run: the rule
cuts every such page once; one cut has fewer faults than the whole reading
and still some, in the piece that holds two columns; cut again, no page holds
a part twice and fewer than 5 pages in 100 gain or lose a duty line.

`long` reads the 151 two column pages of the long and repeated CVs of
`ocr_repeat` as the application does, and the report holds them against the
whole readings `ocr_repeat` stored. The first count of this was made on
2026-11-28 by a script that was not kept, so neither the numbers nor
`ocr_impact` could be made again from the repository; added on 2026-11-29.
Expectations, written before this run, with the numbers of the first count
known (no page twice, one unanswered): no page holds a part twice, at most
one is left unanswered, and fewer than 5 pages in 100 gain or lose a duty
line.

Steps: `task eval-ocr-columns -- find` (no model, a few minutes), `-- read`
(needs `task up` and the GPU, about half an hour; progress lines for `task
follow`), `-- marks` (the same, about half an hour), `-- three` (about 20
minutes), `-- long` (after `eval-ocr-repeat -- read`
and `-- read --trials`; about 20 minutes), `-- report` writes
`eval/results/ocr_columns.md` (counts and ids, no text).

What this does not do: try ruled or shaded columns, a full width footer or a
real scan.
"""

import argparse
import io
import json
import sys
import time
from collections import Counter
from collections.abc import Callable
from pathlib import Path

from PIL import Image, ImageDraw

from eval import format_pdf, ocr_cases, ocr_repeat, ocr_skip, progress
from src.knowledge import ocr, page_columns

HERE = Path(__file__).parent
WORK = HERE.parent / "data" / "ocr-columns"
FOUND_PATH = WORK / "found.json"
PAGES_PATH = WORK / "pages.json"
REPORT_PATH = HERE / "results" / "ocr_columns.md"
MARKS_PATH = WORK / "marks.json"
THREE_PATH = WORK / "three.json"
# Written by `long` where `ocr_impact` reads it.
APART_PATH = ocr_repeat.WORK / "columns.json"
WAYS_OF_THREE = ("whole", "one cut", "application")
# Where the three columns start and how many characters each line holds.
THIRDS, THIRD_WIDTH = (60, 460, 860), 28
LAYOUTS = (
    "single",
    "dated",
    "timeline",
    "labels",
    "double",
    "headed",
    "sidebar",
)
ONE_COLUMN = ("single", "dated", "timeline", "labels")
# Where the text beside a column of dates or labels starts, and the words
# the "labels" layout puts in that column.
BESIDE, BESIDE_WIDTH = 330, 62
LABELS = (
    "Work experience",
    "Position held",
    "Name of employer",
    "Company and role",
    "Main activities",
    "Type of business",
)
# The layouts read by the model: the new ones. Two equal columns were read
# both ways in the trials of `ocr_repeat`.
READ = ("headed", "sidebar")
READ_RECUR, READ_DIFFER = 8, 4
NAME = "Deniz Arslan"
CONTACT = "deniz.arslan@example.com | +90 500 000 00 00 | Izmir"
# The summary under the name of a headed page: long enough to run across
# the whole page. The first form of this layout used one short sentence that
# ended before the middle, so no header crossed the columns at all.
SUMMARY = (
    "Twenty years in operations and software support, the last eight of "
    "them leading small teams that keep billing, payment and warehouse "
    "systems running through audits, migrations and the busy end of each "
    "year, with a steady habit of writing down what was learned."
)
SIDE_LINES = (
    NAME,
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
    "Python",
    "Jira",
    "Git",
    "",
    "EDUCATION",
    "BSc, Lakeside",
    "University",
    "",
    "CERTIFICATES",
    "ITIL basics",
    "Scrum basics",
    "",
    "LANGUAGES",
    "English",
    "Turkish",
)
# Where the wide column of a sidebar page starts, and its characters a line.
MAIN_LEFT, MAIN_WIDTH, SIDE_WIDTH = 360, 62, 18
STEP = int(format_pdf.FONT_SIZE * 1.7)


def draw_lines(
    draw: ImageDraw.ImageDraw, lines: list[str], left: int, top: int
) -> None:
    """Draw lines from a corner downwards."""
    font = ocr_cases.load_font(format_pdf.FONT_SIZE)
    for number, line in enumerate(lines):
        draw.text((left, top + STEP * number), line, fill="black", font=font)


def blank_page() -> tuple[Image.Image, ImageDraw.ImageDraw]:
    """A white page and the means to draw on it."""
    image = Image.new("RGB", ocr_cases.PAGE_SIZE, "white")
    return image, ImageDraw.Draw(image)


def dated_line(line: str) -> tuple[str, str]:
    """A job line as its name and its dates; any other line whole."""
    name, gap, dates = line.partition("    ")
    return (name, dates) if gap else (line, "")


def draw_dated(text: str) -> list[tuple[Image.Image, str]]:
    """One column, the dates of a job set at the right edge."""
    font = ocr_cases.load_font(format_pdf.FONT_SIZE)
    lines = []
    for line in text.split("\n"):
        name, dates = dated_line(line)
        parts = format_pdf.wrap(name, format_pdf.WIDTH["single"])
        lines += [(parts[0], dates)] + [(p, "") for p in parts[1:]]
    fit = format_pdf.page_lines("single")
    pages = []
    for start in range(0, len(lines), fit):
        image, draw = blank_page()
        chunk = lines[start : start + fit]
        draw_lines(draw, [n for n, _ in chunk], ocr_cases.MARGIN, 80)
        for number, (_, dates) in enumerate(chunk):
            if dates:
                right = image.width - ocr_cases.MARGIN
                draw.text(
                    (right - draw.textlength(dates, font), 80 + STEP * number),
                    dates,
                    fill="black",
                    font=font,
                )
        words = "\n".join(f"{n} {d}".strip() for n, d in chunk)
        pages.append((image, words))
    return pages


def beside_rows(text: str, labels: bool) -> list[tuple[str, list[str]]]:
    """The jobs as rows: what stands in the left column, and the lines.

    One duty line a job, so that a page holds ten entries or more: with the
    full lists a page had five or six, too few lines on the narrow side for
    the rule to see a column at all, and the first run of these layouts tried
    nothing.
    """
    rows: list[tuple[str, list[str]]] = [("", [])]
    for line in text.split("\n"):
        name, dates = dated_line(line)
        wrapped = format_pdf.wrap(name, BESIDE_WIDTH)
        if dates:
            label = LABELS[len(rows) % len(LABELS)] if labels else dates
            kept = [f"{name} {dates}"] if labels else wrapped
            rows.append((label, kept))
        elif line.strip() and (len(rows) == 1 or len(rows[-1][1]) < 2):
            rows[-1][1].extend(wrapped)
    return rows


def draw_beside(text: str, labels: bool) -> list[tuple[Image.Image, str]]:
    """A column of dates or labels, each on the first row of its entry."""
    fit = format_pdf.page_lines("single")
    pages: list[tuple[Image.Image, str]] = []
    image, draw = blank_page()
    words: list[str] = []
    row = 0
    for label, lines in beside_rows(text, labels):
        if not lines:
            continue
        if words and row + len(lines) > fit:
            pages.append((image, "\n".join(words)))
            image, draw = blank_page()
            words, row = [], 0
        draw_lines(draw, [label], ocr_cases.MARGIN, 80 + STEP * row)
        draw_lines(draw, lines, BESIDE, 80 + STEP * row)
        words += [f"{label} {lines[0]}".strip(), *lines[1:]]
        row += len(lines) + 1
    return [*pages, (image, "\n".join(words))]


def draw_columns(
    text: str, header: list[str]
) -> list[tuple[Image.Image, str]]:
    """Two equal columns; `header` lines across the first page above them."""
    lines = format_pdf.wrap(text, format_pdf.WIDTH["double"])
    pages = []
    start = 0
    while start < len(lines):
        top_lines = header if not pages else []
        top = 80 + STEP * (len(top_lines) + 1 if top_lines else 0)
        fit = (ocr_cases.PAGE_SIZE[1] - 80 - top) // STEP
        chunk = lines[start : start + 2 * fit]
        half = min((len(chunk) + 1) // 2, fit)
        image, draw = blank_page()
        draw_lines(draw, top_lines, ocr_cases.MARGIN, 80)
        draw_lines(draw, chunk[:half], ocr_cases.MARGIN, top)
        draw_lines(draw, chunk[half:], ocr_cases.PAGE_SIZE[0] // 2 + 20, top)
        pages.append((image, "\n".join(top_lines + chunk)))
        start += 2 * fit
    return pages


def draw_sidebar(
    text: str, column: tuple[str, ...] = SIDE_LINES
) -> list[tuple[Image.Image, str]]:
    """A narrow column on the first page beside the wide one with the jobs."""
    main = format_pdf.wrap(text, MAIN_WIDTH)
    fit = format_pdf.page_lines("single")
    pages = []
    for start in range(0, len(main), fit):
        side = [s[:SIDE_WIDTH] for s in column] if not pages else []
        chunk = main[start : start + fit]
        image, draw = blank_page()
        draw_lines(draw, side, ocr_cases.MARGIN, 80)
        draw_lines(draw, chunk, MAIN_LEFT, 80)
        pages.append((image, "\n".join(side + chunk)))
    return pages


def draw_three(text: str) -> list[tuple[Image.Image, str]]:
    """Three equal columns, filled one after the other."""
    lines = format_pdf.wrap(text, THIRD_WIDTH)
    fit = format_pdf.page_lines("single")
    pages = []
    for start in range(0, len(lines), 3 * fit):
        chunk = lines[start : start + 3 * fit]
        each = min((len(chunk) + 2) // 3, fit)
        image, draw = blank_page()
        for number, left in enumerate(THIRDS):
            part = chunk[number * each : (number + 1) * each]
            draw_lines(draw, part, left, 80)
        pages.append((image, "\n".join(chunk)))
    return pages


def drawn(text: str, layout: str) -> list[tuple[Image.Image, str]]:
    """The pages of a CV in a layout, each with the words drawn on it."""
    if layout == "three":
        return draw_three(text)
    if layout == "dated":
        return draw_dated(text)
    if layout in ("timeline", "labels"):
        return draw_beside(text, layout == "labels")
    if layout == "headed":
        width = format_pdf.WIDTH["single"]
        header = [NAME, CONTACT, ""] + format_pdf.wrap(SUMMARY, width)
        return draw_columns("\n".join(text.split("\n")[3:]), header)
    if layout == "sidebar":
        return draw_sidebar(text)
    lines = format_pdf.wrap(text, format_pdf.WIDTH[layout])
    return list(
        zip(
            format_pdf.draw_pages(lines, layout),
            ["\n".join(p) for p in ocr_skip.drawn_pages(text, layout)],
            strict=False,
        )
    )


def has_two(layout: str, page: int) -> bool:
    """Tell whether a page of a layout is drawn with two columns."""
    if layout in ("double", "headed"):
        return True
    return layout == "sidebar" and page == 1


def pdf_of(images: list[Image.Image]) -> bytes:
    """Page images as an image-only PDF."""
    out = io.BytesIO()
    images[0].save(out, format="PDF", save_all=True, append_images=images[1:])
    return out.getvalue()


def documents() -> list[tuple[str, str, str]]:
    """Every made-up CV of one person: kind, id, text."""
    return [
        (
            "recur" if recur else "differ",
            f"{'recur' if recur else 'differ'}-{seed + 1:02d}",
            ocr_repeat.one_person(seed, recur),
        )
        for recur in (True, False)
        for seed in range(ocr_repeat.PEOPLE)
    ]


def pages_of(key: str, text: str, layout: str) -> list[dict]:
    """The pages of one document as the application draws them."""
    pages = drawn(text, layout)
    pngs = ocr.load_pages(pdf_of([image for image, _ in pages]))
    return [
        {"id": key, "layout": layout, "page": n, "png": png, "drawn": words}
        for n, (png, (_, words)) in enumerate(zip(pngs, pages, strict=True), 1)
    ]


def columns_of(png: bytes) -> page_columns.Columns | None:
    """Where the columns of a page the application drew are."""
    with Image.open(io.BytesIO(ocr.unframed(png))) as page:
        return page_columns.find(page)


def find() -> list[dict]:
    """Look for columns on every drawn page; no model."""
    WORK.mkdir(parents=True, exist_ok=True)
    todo = [(k, t, lay) for _, k, t in documents() for lay in LAYOUTS]
    todo += [
        (key, text, layout)
        for _, key, layout, text in ocr_repeat.jobs()
        if layout in ("single", "double")
    ]
    rows = []
    started = time.monotonic()
    for done, (key, text, layout) in enumerate(todo, 1):
        for page in pages_of(key, text, layout):
            rows.append(
                {
                    "id": key,
                    "layout": layout,
                    "page": page["page"],
                    "found": columns_of(page["png"]) is not None,
                    "narrow": ocr.narrow_column(page["png"]) is not None,
                    "blank": not page["drawn"].strip(),
                }
            )
        progress.show("ocr columns find", done, len(todo), started)
    FOUND_PATH.write_text(json.dumps(rows), encoding="utf-8")
    return rows


def by_columns(reader: Callable[[bytes], str], png: bytes) -> str | None:
    """Read a page one column at a time; None when it has one column."""
    with Image.open(io.BytesIO(ocr.unframed(png))) as page:
        columns = page_columns.find(page)
        if columns is None:
            return None
        parts = [
            ocr.to_png(part) for part in page_columns.pieces(page, columns)
        ]
    return "\n".join(reader(part).strip() for part in parts)


def read_set() -> list[tuple[str, str, str]]:
    """The documents the model reads, in the new layouts."""
    all_of = documents()
    recur = [d for d in all_of if d[0] == "recur"][:READ_RECUR]
    differ = [d for d in all_of if d[0] == "differ"][:READ_DIFFER]
    return [
        (key, text, layout)
        for _, key, text in recur + differ
        for layout in READ
    ]


def read(reader: Callable[[bytes], str]) -> list[dict]:
    """Read every page whole, as today, and by its columns."""
    WORK.mkdir(parents=True, exist_ok=True)
    rows = []
    todo = read_set()
    started = time.monotonic()
    for done, (key, text, layout) in enumerate(todo, 1):
        for page in pages_of(key, text, layout):
            png = page.pop("png")
            row = {**page, "two": has_two(layout, page["page"])}
            try:
                row["whole"], row["halved"] = ocr.read_whole_or_halved(
                    reader, png
                )
            except ocr.OcrError:
                row["whole"], row["halved"] = None, True
            row["found"] = columns_of(png) is not None
            try:
                row["columns"] = by_columns(reader, png)
                row["unanswered"] = False
            except ocr.OcrError:
                row["columns"], row["unanswered"] = None, True
            rows.append(row)
        PAGES_PATH.write_text(json.dumps(rows), encoding="utf-8")
        progress.show("ocr columns", done, len(todo), started)
    return rows


def marks_set() -> list[tuple[str, str, str]]:
    """The documents `marks` reads: id, text, layout."""
    ordinary = [(key, text, "double") for key, text in ocr_skip.sources()]
    headed = [(k, t) for k, t, lay in read_set() if lay == READ[0]]
    more = [
        (k, t, layout)
        for layout in ("timeline", "labels", "three")
        for k, t in headed
    ]
    return ordinary + read_set() + more


def side_missing(row: dict, drawn: str, got: str) -> int:
    """Lines of the sidebar a first page's text does not hold."""
    if row["layout"] != "sidebar" or row["page"] != 1:
        return 0
    text = " ".join(ocr_skip.tokens(got))
    lines = [" ".join(ocr_skip.tokens(line)) for line in SIDE_LINES]
    return sum(bool(line) and line not in text for line in lines)


def judged_page(reader: Callable[[bytes], str], page: dict) -> dict:
    """What the application does with a page, and what it was worth."""
    png = page.pop("png")
    row = {k: page[k] for k in ("id", "layout", "page")}
    try:
        text, halved, column = ocr.read_page_image(reader, png)
        mended, marked = ocr.checked_page(reader, png, text, column)
    except ocr.OcrError:
        return {**row, "failed": True}
    words = page["drawn"]
    before = ocr_skip.in_order(words, text)
    added, lost = duty_lines(words, mended)
    return {
        **row,
        "side_missing": side_missing(row, words, mended),
        "duty_added": added,
        "duty_lost": lost,
        "failed": False,
        "halved": halved,
        "marked": marked or halved,
        "lacked": words_held(words, text) < 1.0 or before < 1.0,
        "gained": round(ocr_skip.in_order(words, mended) - before, 3),
        "repeated": max(
            ocr_skip.repeats(words, mended) - ocr_skip.repeats(words, text), 0
        ),
        "twice": ocr_repeat.counted(words, mended)["again"]
        >= ocr_repeat.WRITTEN_AGAIN,
        "held": round(words_held(words, mended), 3),
        "order": round(ocr_skip.in_order(words, mended), 3),
    }


def marks(
    reader: Callable[[bytes], str], layouts: list[str] | None = None
) -> list[dict]:
    """Read pages as the application does and keep what it did.

    With `layouts`, only those are read again and the rows of the others,
    from an earlier run, are kept.
    """
    WORK.mkdir(parents=True, exist_ok=True)
    todo = [d for d in marks_set() if not layouts or d[2] in layouts]
    rows = []
    if layouts:
        earlier = json.loads(MARKS_PATH.read_text(encoding="utf-8"))
        rows = [r for r in earlier if r["layout"] not in layouts]
    started = time.monotonic()
    for done, (key, text, layout) in enumerate(todo, 1):
        for page in pages_of(key, text, layout):
            if page["drawn"].strip():
                rows.append(judged_page(reader, page))
        MARKS_PATH.write_text(json.dumps(rows), encoding="utf-8")
        progress.show("ocr marks", done, len(todo), started)
    return rows


def mark_lines(rows: list[dict]) -> list[str]:
    """The table of what the application did."""
    lines = [
        "",
        "## The application's reading and its second look",
        "",
        "| Layout | Pages | Failed | Read in halves | Marked | Marked, "
        "nothing lacked | Second look gained | made worse | wrote twice | "
        "Part twice | Words held, lowest | Words in order, lowest | Sidebar "
        "lines missing (pages) | Duty lines added | lost |",
        "|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|",
    ]
    for layout in ("double", *READ, "timeline", "labels", "three"):
        mine = [r for r in rows if r["layout"] == layout]
        got = [r for r in mine if not r["failed"]]
        lines.append(
            f"| {layout} | {len(mine)} | {len(mine) - len(got)} | "
            f"{sum(r['halved'] for r in got)} | "
            f"{sum(r['marked'] for r in got)} | "
            f"{sum(r['marked'] and not r['lacked'] for r in got)} | "
            f"{sum(r['gained'] > 0 for r in got)} | "
            f"{sum(r['gained'] < 0 for r in got)} | "
            f"{sum(r['repeated'] > 0 for r in got)} | "
            f"{sum(r['twice'] for r in got)} | "
            f"{min((r['held'] for r in got), default=0):.3f} | "
            f"{min((r['order'] for r in got), default=0):.3f} | "
            f"{sum(r.get('side_missing', 0) for r in got)} "
            f"({sum(r.get('side_missing', 0) > 0 for r in got)}) | "
            f"{sum(r.get('duty_added', 0) for r in got)} | "
            f"{sum(r.get('duty_lost', 0) for r in got)} |"
        )
    return lines


def one_cut(png: bytes) -> list[bytes]:
    """The pieces of a page cut once only."""
    with Image.open(io.BytesIO(ocr.unframed(png))) as image:
        columns = page_columns.find(image)
        if columns is None:
            return [png]
        parts = page_columns.pieces(image, columns)
        return [ocr.to_png(part) for part in parts]


def three_ways(reader: Callable[[bytes], str], png: bytes) -> dict:
    """One page of three columns read whole, cut once and in full."""
    small = one_cut(png)
    row = {"pieces": len(small), "cut_pieces": len(ocr.column_pieces(png))}
    for way in WAYS_OF_THREE:
        try:
            if way == "whole":
                text, halved = ocr.read_whole_or_halved(reader, png)
            elif way == "application":
                text, halved, _ = ocr.read_page_image(reader, png)
            else:
                read = [ocr.read_whole_or_halved(reader, p) for p in small]
                text = "\n".join(part.strip() for part, _ in read)
                halved = any(h for _, h in read)
        except ocr.OcrError:
            text, halved = None, True
        row[way] = text
        row[f"{way}: late"] = halved
    return row


def three(reader: Callable[[bytes], str]) -> list[dict]:
    """Read the three column pages of the documents `read` takes."""
    WORK.mkdir(parents=True, exist_ok=True)
    rows = []
    todo = [
        (key, text) for key, text, layout in read_set() if layout == READ[0]
    ]
    started = time.monotonic()
    for done, (key, text) in enumerate(todo, 1):
        for page in pages_of(key, text, "three"):
            png = page.pop("png")
            rows.append({**page, **three_ways(reader, png)})
        THREE_PATH.write_text(json.dumps(rows), encoding="utf-8")
        progress.show("ocr three", done, len(todo), started)
    return rows


def three_lines(rows: list[dict]) -> list[str]:
    """The table of the three column pages."""
    lines = [
        "",
        "## Three columns",
        "",
        f"{len(rows)} pages. Pieces of a page cut once: "
        f"{dict(sorted(Counter(r['pieces'] for r in rows).items()))}; as the "
        "application cuts it: "
        f"{dict(sorted(Counter(r['cut_pieces'] for r in rows).items()))}.",
        "",
        "| Way | Read in halves | With a part twice | Duty lines added "
        "(pages) | Duty lines lost (pages) | Words held, lowest | Words in "
        "order, lowest |",
        "|---|---|---|---|---|---|---|",
    ]
    for way in WAYS_OF_THREE:
        got = [r for r in rows if r[way] is not None]
        duty = [duty_lines(r["drawn"], r[way]) for r in got]
        twice = sum(
            ocr_repeat.counted(r["drawn"], r[way])["again"]
            >= ocr_repeat.WRITTEN_AGAIN
            for r in got
        )
        held = [words_held(r["drawn"], r[way]) for r in got]
        order = [ocr_skip.in_order(r["drawn"], r[way]) for r in got]
        lines.append(
            f"| {way} | {sum(r[f'{way}: late'] for r in rows)} | {twice} | "
            f"{sum(a for a, _ in duty)} ({sum(a > 0 for a, _ in duty)}) | "
            f"{sum(b for _, b in duty)} ({sum(b > 0 for _, b in duty)}) | "
            f"{min(held, default=0):.3f} | {min(order, default=0):.3f} |"
        )
    return lines


def every_duty() -> set[str]:
    """Every duty line `one_person` can write, as words."""
    return {
        " ".join(ocr_skip.tokens(f"{v} {t} {e}"))
        for v in ocr_repeat.VERBS
        for t in ocr_repeat.THINGS
        for e in ocr_repeat.ENDS
    }


def duty_lines(page: str, got: str) -> tuple[int, int]:
    """Duty lines the text holds more often than the page, and fewer."""
    on_page = " ".join(ocr_skip.tokens(page))
    in_text = " ".join(ocr_skip.tokens(got))
    duties = every_duty()
    want = Counter({d: n for d in duties if (n := on_page.count(d))})
    have = Counter({d: n for d in duties if (n := in_text.count(d))})
    return (have - want).total(), (want - have).total()


def words_held(page: str, got: str) -> float:
    """The share of the page's words the text holds, in any order."""
    want = Counter(ocr_skip.tokens(page))
    held = (want & Counter(ocr_skip.tokens(got))).total()
    return held / want.total() if want else 1.0


def read_lines(rows: list[dict]) -> list[str]:
    """The table of the two ways of reading."""
    lines = [
        "",
        "## Read whole and by columns",
        "",
        "Pages where columns were found when this was run; the others are "
        "read whole either way. Since the quarter rule the application reads "
        "a sidebar page whole: the table is why that loses nothing.",
        "",
        "| Layout | Way | Pages | No answer | With a part twice | Duty lines "
        "added (pages) | Duty lines lost (pages) | Words held, lowest | Words "
        "in order, lowest |",
        "|---|---|---|---|---|---|---|---|---|",
    ]
    for layout in READ:
        mine = [r for r in rows if r["layout"] == layout and r["found"]]
        for way in ("whole", "columns"):
            got = [r for r in mine if r[way] is not None]
            duty = [duty_lines(r["drawn"], r[way]) for r in got]
            twice = sum(
                ocr_repeat.counted(r["drawn"], r[way])["again"]
                >= ocr_repeat.WRITTEN_AGAIN
                for r in got
            )
            late = sum(
                r["halved"] if way == "whole" else r["unanswered"]
                for r in mine
            )
            held = [words_held(r["drawn"], r[way]) for r in got]
            order = [ocr_skip.in_order(r["drawn"], r[way]) for r in got]
            lines.append(
                f"| {layout} | {way} | {len(mine)} | {late} | {twice} | "
                f"{sum(a for a, _ in duty)} ({sum(a > 0 for a, _ in duty)}) | "
                f"{sum(b for _, b in duty)} ({sum(b > 0 for _, b in duty)}) | "
                f"{min(held, default=0):.3f} | {min(order, default=0):.3f} |"
            )
    return lines


def long_documents() -> list[tuple[str, str, str]]:
    """The long and repeated CVs of two columns: set, id, text."""
    every = ocr_repeat.jobs() + ocr_repeat.trial_sources()
    return [
        (name, key, text)
        for name, key, layout, text in every
        if layout == "double" and name != ocr_repeat.SETS[0]
    ]


def apart_page(reader: Callable[[bytes], str], png: bytes) -> dict:
    """A page as the application reads it; no text when it gives up."""
    found = len(ocr.column_pieces(png)) > 1
    try:
        text, halved, column = ocr.read_page_image(reader, png)
        text, _ = ocr.checked_page(reader, png, text, column)
    except ocr.OcrError:
        return {"found": found, "halved": True, "text": None}
    return {"found": found, "halved": halved, "text": text}


def long_pages(reader: Callable[[bytes], str]) -> list[dict]:
    """Read every long and repeated two column page, keeping the texts."""
    rows = []
    todo = long_documents()
    started = time.monotonic()
    for done, (name, key, text) in enumerate(todo, 1):
        pngs = ocr.load_pages(format_pdf.make_pdf(text, "double"))
        pages = ocr_skip.drawn_pages(text, "double")
        for number, (png, drawn) in enumerate(
            zip(pngs, pages, strict=False), 1
        ):
            place = {"set": name, "id": key, "page": number}
            place["drawn"] = "\n".join(drawn)
            rows.append({**place, **apart_page(reader, png)})
        APART_PATH.write_text(json.dumps(rows), encoding="utf-8")
        progress.show("ocr columns long", done, len(todo), started)
    return rows


def whole_readings() -> dict[tuple, dict]:
    """The whole readings `ocr_repeat` stored, by set, id and page."""
    rows = []
    for path in (ocr_repeat.PAGES_PATH, ocr_repeat.TRIALS_PATH):
        rows += json.loads(path.read_text(encoding="utf-8"))
    return {
        (r["set"], r["id"], r["page"]): r
        for r in rows
        if r["layout"] == "double"
    }


def long_row(way: str, pages: list[tuple[str, str | None, bool]]) -> str:
    """One line of the long table from (drawn, text, halved) pages."""
    got = [(drawn, text) for drawn, text, _ in pages if text is not None]
    duty = [duty_lines(drawn, text) for drawn, text in got]
    twice = sum(
        ocr_repeat.counted(drawn, text)["again"] >= ocr_repeat.WRITTEN_AGAIN
        for drawn, text in got
    )
    held = [words_held(drawn, text) for drawn, text in got]
    return (
        f"| {way} | {len(pages)} | {sum(h for _, _, h in pages)} | "
        f"{len(pages) - len(got)} | {twice} | "
        f"{sum(a for a, _ in duty)} ({sum(a > 0 for a, _ in duty)}) | "
        f"{sum(b for _, b in duty)} ({sum(b > 0 for _, b in duty)}) | "
        f"{min(held, default=0):.3f} |"
    )


def long_lines(rows: list[dict], whole: dict[tuple, dict]) -> list[str]:
    """The long and repeated CVs, read whole and as the application does."""
    before = [whole[(r["set"], r["id"], r["page"])] for r in rows]
    return [
        "",
        "## The long and repeated CVs of two columns",
        "",
        "The pages of `ocr_repeat`. Whole: its stored readings. Application: "
        f"read now; columns were found on {sum(r['found'] for r in rows)} of "
        f"{len(rows)} pages.",
        "",
        "| Way | Pages | Read in halves | Unanswered | With a part twice | "
        "Duty lines added (pages) | Duty lines lost (pages) | Words held, "
        "lowest |",
        "|---|---|---|---|---|---|---|---|",
        long_row(
            "whole",
            [
                (
                    r["drawn"],
                    b.get("text"),
                    bool(b.get("halved") or b["failed"]),
                )
                for r, b in zip(rows, before, strict=True)
            ],
        ),
        long_row(
            "application",
            [(r["drawn"], r["text"], r["halved"]) for r in rows],
        ),
    ]


def report(found: list[dict], rows: list[dict]) -> str:
    """Write the counts; ids only, no text."""
    lines = [
        "# OCR: the two columns of a page read apart",
        "",
        "`eval/ocr_columns.py`, made-up CVs. The expectations are in the "
        "module and were written before the first run.",
        "",
        "## Where columns are found",
        "",
        "| Layout | Pages with two columns | Found | Pages with one column | "
        "Found | Narrow column read by itself |",
        "|---|---|---|---|---|---|",
    ]
    for layout in LAYOUTS:
        mine = [r for r in found if r["layout"] == layout and not r["blank"]]
        two = [r for r in mine if has_two(layout, r["page"])]
        one = [r for r in mine if not has_two(layout, r["page"])]
        lines.append(
            f"| {layout} | {len(two)} | {sum(r['found'] for r in two)} | "
            f"{len(one)} | {sum(r['found'] for r in one)} | "
            f"{sum(r.get('narrow', False) for r in mine)} |"
        )
    if rows:
        lines += read_lines(rows)
    if APART_PATH.exists():
        apart = json.loads(APART_PATH.read_text("utf-8"))
        lines += long_lines(apart, whole_readings())
    if THREE_PATH.exists():
        lines += three_lines(json.loads(THREE_PATH.read_text("utf-8")))
    if MARKS_PATH.exists():
        lines += mark_lines(json.loads(MARKS_PATH.read_text("utf-8")))
    lines += [
        "",
        "## Limits",
        "",
        "- Made-up CVs, one font, a clean render with straight columns.",
        "- A line or a shade between columns, a full width footer and a "
        "skewed scan were not tried; three columns only in one form.",
        "- A short continuation page of the timeline layout can lose the "
        "dates at its left (seen once on 2026-11-29, read whole as well; "
        "the page is not marked).",
        "",
    ]
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    """Look for columns, read the pages or write the report."""
    cli = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    cli.add_argument(
        "command",
        choices=("find", "read", "marks", "three", "long", "report"),
    )
    cli.add_argument("--layout", action="append", help="with marks")
    args = cli.parse_args(argv)
    if args.command == "marks" and args.layout:
        marks(ocr.recognise_page, args.layout)
        ocr.unload_model()
        return 0
    if args.command == "find":
        find()
        return 0
    runs = {"read": read, "marks": marks, "three": three, "long": long_pages}
    if args.command in runs:
        runs[args.command](ocr.recognise_page)
        ocr.unload_model()
        return 0
    found = json.loads(FOUND_PATH.read_text(encoding="utf-8"))
    rows = (
        json.loads(PAGES_PATH.read_text(encoding="utf-8"))
        if PAGES_PATH.exists()
        else []
    )
    text = report(found, rows)
    REPORT_PATH.write_text(text, encoding="utf-8")
    print(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
