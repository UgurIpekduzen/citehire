"""How often the OCR model leaves a part of a page unread, and where.

Found on 2026-11-27 while judging identity on page images: half of one CV and
the name line of another were not read, with no error. This module draws
made-up CVs as pages, reads them as the application does and compares each
page's text with what was drawn on it.

Expectations, written on 2026-11-27 before the first page was read:

- parts are skipped on some pages, fewer than 5 in 100;
- most skips are at the top of a page;
- a page with a skip gives clearly fewer characters for its ink than a page
  read whole, so the two could be told apart without knowing the text.

A second look was added after the first run showed the skips to be at the
top and the ink to say nothing: the top part of each page is read by itself
and its lines are looked for in the page's text. Expectation, written on
2026-11-27 before it was run: it flags every page with a skip and fewer than
5 in 100 of the pages read whole.

A line of a page counts as read when at least half of its words of three
letters or more are in the page's text. A page has a skip when three lines
in a row are missing, or a tenth of its lines.

Steps: `task eval-ocr-skip -- read` (needs `task up` and the GPU, about half
an hour; progress lines for `task follow`), then `-- report` writes
`eval/results/ocr_skip.md` (counts and ids, no text).

What this does not do: say how real scans read (clean render, one font), or
see a line that was read wrong but mostly there.
"""

import argparse
import io
import json
import re
import statistics
import sys
import time
from collections.abc import Callable
from pathlib import Path

import pypdfium2
from PIL import Image

from eval import (
    demo,
    demo_set,
    format_pdf,
    format_set,
    identity_unseen,
    progress,
)
from src.knowledge import ocr

HERE = Path(__file__).parent
WORK = HERE.parent / "data" / "ocr-skip"
PAGES_PATH = WORK / "pages.json"
REPORT_PATH = HERE / "results" / "ocr_skip.md"
RUN_LINES = 3
MISSING_SHARE = 0.1
# A pixel darker than this is ink on the white page.
INK_LEVEL = 128


# How much of a page's height the second look reads, from the top, and how
# many of its lines must be absent from the page's text to flag the page.
TOP_SHARE = 0.4
FLAG_LINES = 2


def top_of(pdf: bytes, number: int) -> bytes:
    """The top part of a page, framed like a whole page."""
    document = pypdfium2.PdfDocument(pdf)
    try:
        image = document[number].render(scale=ocr.PAGE_SCALE).to_pil()
    finally:
        document.close()
    box = (0, 0, image.width, round(image.height * TOP_SHARE))
    return ocr.to_png(image.crop(box))


def top_missing(top: str, whole: str) -> int:
    """How many lines read from the top are not in the page's text.

    The last line is left out: the cut may have gone through it.
    """
    lines = [line for line in top.splitlines() if words(line)]
    return len(missing_lines(lines[:-1], whole))


def sources() -> list[tuple[str, str]]:
    """The made-up CV texts: an id and the text, each once."""
    rows = [
        (f"format-{i['id']}-{i['variant']}", i["text"])
        for i in format_set.read_items()
        if i["variant"] in format_pdf.SHAPES
    ]
    rows += [
        (f"demo-{c.key}", demo.cv_text(c))
        for c in demo_set.CANDIDATES
        if not c.refused
    ]
    for name, entries in (
        (
            "unseen4",
            json.loads(identity_unseen.set_path(4).read_text("utf-8")),
        ),
        ("gemini", identity_unseen.pasted("gemini")),
    ):
        rows += [(f"{name}-{e['id']}", e["text"]) for e in entries]
    return rows


def ink_of(png: bytes) -> int:
    """Count the dark pixels of a page image."""
    with Image.open(io.BytesIO(png)) as image:
        return sum(image.convert("L").histogram()[:INK_LEVEL])


def drawn_pages(text: str, layout: str) -> list[list[str]]:
    """The lines `format_pdf` draws on each page of a CV."""
    lines = format_pdf.wrap(text, format_pdf.WIDTH[layout])
    size = format_pdf.page_lines(layout)
    return [lines[n : n + size] for n in range(0, len(lines), size)]


def words(text: str) -> set[str]:
    """The words of three letters or more, folded."""
    return set(re.findall(r"\w{3,}", identity_unseen.fold(text)))


def missing_lines(drawn: list[str], read: str) -> list[int]:
    """The places of the drawn lines that the page's text does not hold."""
    seen = words(read)
    gone = []
    for number, line in enumerate(drawn):
        own = words(line)
        if own and len(own & seen) * 2 < len(own):
            gone.append(number)
    return gone


def judged(drawn: list[str], read: str) -> dict:
    """Say whether a page has a skip, and where it starts."""
    counted = [n for n, line in enumerate(drawn) if words(line)]
    gone = set(missing_lines(drawn, read))
    run = best = 0
    for number in counted:
        run = run + 1 if number in gone else 0
        best = max(best, run)
    share = len(gone) / len(counted) if counted else 0.0
    skip = best >= RUN_LINES or share >= MISSING_SHARE
    first = min(gone) if gone else None
    return {
        "lines": len(counted),
        "missing": len(gone),
        "longest": best,
        "skip": skip,
        "where": None
        if not skip or first is None
        else ("top" if first < len(drawn) / 3 else "lower"),
    }


def read(reader: Callable[[bytes], str]) -> list[dict]:
    """Draw every CV in both layouts and read it page by page."""
    WORK.mkdir(parents=True, exist_ok=True)
    jobs = [
        (key, text, layout)
        for key, text in sources()
        for layout in format_pdf.LAYOUTS
    ]
    rows = []
    started = time.monotonic()
    for done, (key, text, layout) in enumerate(jobs, 1):
        pdf = format_pdf.make_pdf(text, layout)
        pngs = ocr.load_pages(pdf)
        for number, (png, drawn) in enumerate(
            zip(pngs, drawn_pages(text, layout), strict=False)
        ):
            got = reader(png)
            absent = top_missing(reader(top_of(pdf, number)), got)
            rows.append(
                {
                    "id": key,
                    "layout": layout,
                    "page": number + 1,
                    "ink": ink_of(png),
                    "chars": len(got),
                    "top_missing": absent,
                    **judged(drawn, got),
                }
            )
        PAGES_PATH.write_text(json.dumps(rows), encoding="utf-8")
        progress.show("ocr skip", done, len(jobs), started)
    return rows


def per_ink(row: dict) -> float:
    """Characters read for a thousand dark pixels."""
    return 1000 * row["chars"] / row["ink"] if row["ink"] else 0.0


def report(rows: list[dict]) -> str:
    """Write the counts and how well the ink signal parts the pages."""
    skipped = [r for r in rows if r["skip"]]
    whole = [r for r in rows if not r["skip"]]
    lines = [
        "# OCR: parts of a page left unread",
        "",
        f"`eval/ocr_skip.py`, {len(rows)} pages of made-up CVs drawn as "
        "images. The expectations are in the module and were written before "
        "the first page was read.",
        "",
        "| Layout | Pages | With a skip | At the top |",
        "|---|---|---|---|",
    ]
    for layout in format_pdf.LAYOUTS:
        mine = [r for r in rows if r["layout"] == layout]
        gone = [r for r in mine if r["skip"]]
        top = sum(r["where"] == "top" for r in gone)
        lines.append(f"| {layout} | {len(mine)} | {len(gone)} | {top} |")
    lines += ["", "## Characters for the ink of a page", ""]
    if skipped and whole:
        ratios = sorted(per_ink(r) for r in whole)
        low = ratios[len(ratios) // 100]
        caught = sum(per_ink(r) < low for r in skipped)
        lines += [
            "| Pages | Median | Lowest | Highest |",
            "|---|---|---|---|",
        ]
        for name, mine in (("read whole", whole), ("with a skip", skipped)):
            values = [per_ink(r) for r in mine]
            lines.append(
                f"| {name} | {statistics.median(values):.2f} | "
                f"{min(values):.2f} | {max(values):.2f} |"
            )
        lines += [
            "",
            f"A limit that flags 1 in 100 of the whole pages ({low:.2f}) "
            f"catches {caught} of {len(skipped)} pages with a skip.",
        ]
    if rows and "top_missing" in rows[0]:
        flagged = [r for r in rows if r["top_missing"] >= FLAG_LINES]
        hit = sum(r["skip"] for r in flagged)
        lines += [
            "",
            "## A second look at the top of the page",
            "",
            f"The top {round(TOP_SHARE * 100)}% read by itself; a page is "
            f"flagged when {FLAG_LINES} of its lines or more are not in the "
            "page's text.",
            "",
            "| Pages | Count | Flagged |",
            "|---|---|---|",
            f"| with a skip | {len(skipped)} | {hit} |",
            f"| read whole | {len(whole)} | {len(flagged) - hit} |",
        ]
    lines += [
        "",
        "## Pages with a skip",
        "",
        *[
            f"- {r['id']} {r['layout']} page {r['page']}: {r['missing']} of "
            f"{r['lines']} lines, {r['longest']} in a row, {r['where']}"
            for r in skipped
        ],
        "",
        "## Limits",
        "",
        "- Made-up CVs, one font, a clean render: a real scan differs, and "
        "its ink does not compare with these.",
        "- A line read wrong but half there counts as read.",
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
    rows = json.loads(PAGES_PATH.read_text(encoding="utf-8"))
    text = report(rows)
    REPORT_PATH.write_text(text, encoding="utf-8")
    print(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
