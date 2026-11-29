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

The repair (`ocr.repaired`, the lines of the second look put back into the
page's text) is measured on the pages that had a skip. Expectations, written
on 2026-11-28 before it was run: no line is missing after the repair on the
pages that lost the three lines of a contact block; fewer are missing on the
page that lost half, though some may lie below the part read again; no line
stands twice and the lines keep the order they were drawn in. The first
repair compared line by line and counted the same way; it reported success
while it left the name header out of the half-lost page and put its contact
lines under the references. Both were replaced the same day: the repair puts
the lost beginning back as one piece, and the measure reads the order of the
words. The same expectations hold for it.

Long CVs were added on 2026-11-28: every CV so far was one page, so nothing
was known of the pages after the first, which the application did not look
at twice then (it does since the same day). Four texts are joined into one
document of two to five pages, and every page is measured the same way
(`read --long`). Expectation, written before it was run: later pages lose
parts too, fewer than 5 in 100, and at their start. A flaw found later the
same day: neighbouring texts are often the same CV as written and with its
layout broken, so the first eight documents hold a CV twice.

That run found four pages with no answer in 300 s. Reading such a page
without its border was tried next: three were answered and one was not, and
one of the three was written with lines repeated, which counting the missing
lines had not shown. The application now cuts such a page in two halves after
`config.OCR_PAGE_SECONDS`. Expectation, written on 2026-11-28 before the run
with it (halves cut at the exact middle had answered all four): all four are
answered, they hold at least 95 in 100 of their words with no stretch
repeated, and no page answered whole comes near the limit.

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
import difflib
import io
import json
import re
import statistics
import sys
import time
from collections import Counter
from collections.abc import Callable
from pathlib import Path

from PIL import Image

import config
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
LONG_PATH = WORK / "pages_long.json"
# Texts joined into one long CV: two to five pages, the most the
# application reads.
LONG_PARTS = 4
REPORT_PATH = HERE / "results" / "ocr_skip.md"
RUN_LINES = 3
MISSING_SHARE = 0.1
# A pixel darker than this is ink on the white page.
INK_LEVEL = 128


# The second look is the application's own (`ocr.top_of_page`).


def committed_sources() -> list[tuple[str, str]]:
    """The made-up CV texts that are part of the repository."""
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
    return rows


def sources() -> list[tuple[str, str]]:
    """The made-up CV texts: an id and the text, each once.

    With the held-out sets of the identity trials, which are under data/.
    """
    rows = committed_sources()
    for name, entries in (
        (
            "unseen4",
            json.loads(identity_unseen.set_path(4).read_text("utf-8")),
        ),
        ("gemini", identity_unseen.pasted("gemini")),
    ):
        rows += [(f"{name}-{e['id']}", e["text"]) for e in entries]
    return rows


def long_sources() -> list[tuple[str, str]]:
    """Long CVs: every `LONG_PARTS` texts of `sources` joined."""
    rows = sources()
    return [
        (
            f"long-{n // LONG_PARTS + 1:02d}",
            "\n\n".join(text for _, text in rows[n : n + LONG_PARTS]),
        )
        for n in range(0, len(rows) - LONG_PARTS + 1, LONG_PARTS)
    ]


def ink_of(png: bytes) -> int:
    """Count the dark pixels of a page image."""
    with Image.open(io.BytesIO(png)) as image:
        return sum(image.convert("L").histogram()[:INK_LEVEL])


def drawn_pages(text: str, layout: str) -> list[list[str]]:
    """The lines `format_pdf` draws on each page of a CV."""
    lines = format_pdf.wrap(text, format_pdf.WIDTH[layout])
    # Two columns hold two columns' lines (`format_pdf.draw_pages`).
    size = format_pdf.page_lines(layout) * (2 if layout == "double" else 1)
    return [lines[n : n + size] for n in range(0, len(lines), size)]


def missing_lines(drawn: list[str], read: str) -> list[int]:
    """The places of the drawn lines that the page's text does not hold."""
    return ocr.lines_missing(drawn, read)


def judged(drawn: list[str], read: str) -> dict:
    """Say whether a page has a skip, and where it starts."""
    counted = [n for n, line in enumerate(drawn) if ocr.line_words(line)]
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


# A reading this many times the length of what was drawn has run away: the
# model repeats itself until it is cut.
RUNAWAY = 3


def runaway(drawn: list[str], read: str) -> bool:
    """Tell whether a page's text is far longer than the page."""
    return len(read) > RUNAWAY * max(len("\n".join(drawn)), 1)


def failed_row(drawn: list[str]) -> dict:
    """The row of a page the model gave no answer for."""
    return {
        "ink": 0,
        "chars": 0,
        **judged(drawn, ""),
        "failed": True,
        "halved": False,
        "own_repeats": 0,
        "late_top": False,
        "seconds": 0.0,
        "runaway": False,
        "top_missing": 0,
        "marked": False,
        "repaired": False,
        "repeated": 0,
        "gained": 0.0,
    }


def read(reader: Callable[[bytes], str], long: bool = False) -> list[dict]:
    """Draw every CV in both layouts and read it page by page.

    With `long`, the joined CVs instead, kept in a file of their own.
    """
    WORK.mkdir(parents=True, exist_ok=True)
    jobs = [
        (key, text, layout)
        for key, text in (long_sources() if long else sources())
        for layout in format_pdf.LAYOUTS
    ]
    target = LONG_PATH if long else PAGES_PATH
    rows = []
    started = time.monotonic()
    for done, (key, text, layout) in enumerate(jobs, 1):
        pngs = ocr.load_pages(format_pdf.make_pdf(text, layout))
        for number, (png, drawn) in enumerate(
            zip(pngs, drawn_pages(text, layout), strict=False)
        ):
            place = {"id": key, "layout": layout, "page": number + 1}
            since = time.monotonic()
            try:
                # The application's own way: by columns, in halves when a
                # piece gets no answer; a late second look only marks.
                got, halved, column = ocr.read_page_image(reader, png)
                took = time.monotonic() - since
                top = ocr.second_look(reader, png)
            except ocr.OcrError:
                # Kept and counted: the application would answer 503.
                rows.append({**place, **failed_row(drawn)})
                continue
            absent = ocr.top_lines_missing(top or "", got)
            mended = ocr.repaired(top or "", got, column)
            page_text = "\n".join(drawn)
            rows.append(
                {
                    **place,
                    "ink": ink_of(png),
                    "chars": len(got),
                    "failed": False,
                    "halved": halved,
                    # What the reading itself writes more often than the
                    # page: missing lines alone did not show it.
                    "own_repeats": repeats(page_text, got),
                    "words": round(words_held(page_text, got), 3),
                    "late_top": top is None,
                    "seconds": round(took, 1),
                    "runaway": runaway(drawn, got),
                    "top_missing": absent,
                    # What the application does with this page.
                    "marked": halved
                    or top is None
                    or mended != got
                    or absent >= config.OCR_TOP_LINES,
                    "repaired": mended != got,
                    "repeated": max(
                        repeats(page_text, mended) - repeats(page_text, got), 0
                    ),
                    "gained": round(
                        in_order(page_text, mended) - in_order(page_text, got),
                        3,
                    ),
                    **judged(drawn, got),
                }
            )
        target.write_text(json.dumps(rows), encoding="utf-8")
        progress.show("ocr skip", done, len(jobs), started)
    return rows


REPAIR_PATH = WORK / "repair.json"
REPAIR_RUNS = 3


# Words in a row that count as one stretch for a repeat.
STRETCH = 4


def tokens(text: str) -> list[str]:
    """Every word of a text, case and accents aside."""
    return re.findall(r"\w+", ocr.plain_word(text))


def in_order(drawn: str, got: str) -> float:
    """The share of the drawn page's words the text holds in their order."""
    want, have = tokens(drawn), tokens(got)
    blocks = difflib.SequenceMatcher(None, want, have, autojunk=False)
    same = sum(block.size for block in blocks.get_matching_blocks())
    return same / len(want) if want else 1.0


def words_held(drawn: str, got: str) -> float:
    """The share of the drawn page's words the text holds, in any order."""
    want = Counter(tokens(drawn))
    held = sum((want & Counter(tokens(got))).values())
    return held / want.total() if want else 1.0


def stretches(text: str) -> Counter:
    """How often each stretch of words stands in a text."""
    have = tokens(text)
    return Counter(
        tuple(have[n : n + STRETCH]) for n in range(len(have) - STRETCH + 1)
    )


def repeats(drawn: str, got: str) -> int:
    """Stretches the text holds twice or more, and more than the page does.

    A stretch the page does not hold at all (a seam, a misread word) is not
    a repeat.
    """
    want = stretches(drawn)
    return sum(
        count - max(want[stretch], 1)
        for stretch, count in stretches(got).items()
        if count > max(want[stretch], 1)
    )


def repair(reader: Callable[[bytes], str]) -> list[dict]:
    """Read the pages that had a skip again and repair them."""
    texts = dict(sources())
    bad = [r for r in json.loads(PAGES_PATH.read_text("utf-8")) if r["skip"]]
    rows = []
    started = time.monotonic()
    jobs = [(r, n) for n in range(REPAIR_RUNS) for r in bad]
    for done, (row, number) in enumerate(jobs, 1):
        key, layout, page = row["id"], row["layout"], row["page"] - 1
        png = ocr.load_pages(format_pdf.make_pdf(texts[key], layout))[page]
        drawn = drawn_pages(texts[key], layout)[page]
        got = reader(png)
        top = reader(ocr.top_of_page(png))
        mended = ocr.repaired(top, got)
        page_text = "\n".join(drawn)
        base = repeats(page_text, got)
        rows.append(
            {
                "id": key,
                "layout": layout,
                "run": number + 1,
                "marked": ocr.top_lines_missing(top, got)
                >= config.OCR_TOP_LINES,
                "changed": mended != got,
                "before": round(in_order(page_text, got), 3),
                "after": round(in_order(page_text, mended), 3),
                "repeats": max(repeats(page_text, mended) - base, 0),
                "starts": tokens(mended)[:2] == tokens(page_text)[:2],
            }
        )
        REPAIR_PATH.write_text(json.dumps(rows), encoding="utf-8")
        progress.show("ocr repair", done, len(jobs), started)
    return rows


def marked_lines(rows: list[dict]) -> list[str]:
    """What the application would mark and change, page by page."""
    marked = [r for r in rows if r["marked"]]
    changed = [r for r in rows if r["repaired"]]
    whole = [r for r in changed if not r["skip"]]
    return [
        "",
        "## What the application does",
        "",
        "A page is marked when something stands before its first words in "
        "the second look, or lines are missing; a lost beginning is put "
        "back.",
        "",
        "| Pages | Count | Marked | Changed |",
        "|---|---|---|---|",
        *[
            f"| {name} | {len(mine)} | {sum(r['marked'] for r in mine)} | "
            f"{sum(r['repaired'] for r in mine)} |"
            for name, mine in (
                ("with a skip", [r for r in rows if r["skip"]]),
                ("read whole", [r for r in rows if not r["skip"]]),
            )
        ],
        "",
        f"Marked in all: {len(marked)}. Of the {len(changed)} changed pages, "
        f"{sum(r['gained'] > 0 for r in changed)} hold more of the page in "
        f"order, {sum(r['gained'] < 0 for r in changed)} less, and "
        f"{sum(r['repeated'] > 0 for r in changed)} write something twice. "
        "Changed pages the line count had read as whole: "
        f"{', '.join(f'{r["id"]} {r["layout"]}' for r in whole) or 'none'}.",
    ]


def named(rows: list[dict], key: str) -> str:
    """How many pages a flag stands on, and which ones."""
    mine = [
        f"{r['id']} {r['layout']} page {r['page']}" for r in rows if r.get(key)
    ]
    return f"{len(mine)}" + (f" ({'; '.join(mine)})" if mine else "")


def long_lines(rows: list[dict]) -> list[str]:
    """The long CVs: first pages against the pages after them."""
    lines = [
        "",
        "## Long CVs",
        "",
        f"{LONG_PARTS} texts joined into one document, two to five pages. "
        "The application looks at the top of every page a second time. "
        "Marked counts what it marks, a page read in halves included. The "
        "first eight documents join the same CV twice (as written and with "
        "its layout broken), which no real CV does; every page with no "
        "answer was among them (`ocr_repeat.md`).",
        "",
        "| Pages | Count | With a skip | At the top | Marked | of which with "
        "a skip |",
        "|---|---|---|---|---|---|",
    ]
    for name, mine in (
        ("first", [r for r in rows if r["page"] == 1]),
        ("second and later", [r for r in rows if r["page"] > 1]),
    ):
        skipped = [r for r in mine if r["skip"]]
        marked = [r for r in mine if r["marked"]]
        lines.append(
            f"| {name} | {len(mine)} | {len(skipped)} | "
            f"{sum(r['where'] == 'top' for r in skipped)} | {len(marked)} | "
            f"{sum(r['skip'] for r in marked)} |"
        )
    lines += [
        "",
        "Pages the model gave no answer for within the time limit: "
        f"{named(rows, 'failed')}. Pages whose text ran away (more than "
        f"{RUNAWAY} times the page): {named(rows, 'runaway')}. A page with "
        "no answer counts as a skip above.",
    ]
    if rows and "halved" in rows[0]:
        lines += halved_lines(rows)
    later = [r for r in rows if r["page"] > 1 and (r["marked"] or r["skip"])]
    lines += [
        "",
        "Later pages with a skip or a mark: "
        + (
            "; ".join(
                f"{r['id']} {r['layout']} page {r['page']} "
                f"({r['missing']} of {r['lines']} lines"
                f"{', marked' if r['marked'] else ', not marked'}, in order "
                f"{r['gained']:+.2f}, repeated {r['repeated']})"
                for r in later
            )
            or "none"
        )
        + ".",
    ]
    return lines


def halved_lines(rows: list[dict]) -> list[str]:
    """The pages answered only in halves, repeats and the times."""
    cut = [
        f"{r['id']} {r['layout']} page {r['page']} ({r['missing']} of "
        f"{r['lines']} lines missing, {r['words']:.0%} of the words held, "
        f"{r['own_repeats']} stretches repeated, {r['seconds']:.0f} s)"
        for r in rows
        if r["halved"]
    ]
    whole = [r for r in rows if not r["halved"] and not r["failed"]]
    times = [r["seconds"] for r in whole]
    again = [r["own_repeats"] for r in whole]
    return [
        "",
        f"A page with no answer in {config.OCR_PAGE_SECONDS} s is read in two "
        f"halves. Read that way: {'; '.join(cut) or 'none'}. Late second "
        f"looks: {named(rows, 'late_top')}. A page answered whole took "
        f"{statistics.median(times or [0]):.0f} s in the middle and "
        f"{max(times or [0]):.0f} s at most; "
        f"{sum(n > 0 for n in again)} of them hold a stretch more often than "
        f"drawn, {max(again or [0])} stretches at most.",
    ]


def repair_lines(rows: list[dict]) -> list[str]:
    """The table of the repair runs."""
    lines = [
        "",
        "## The repair",
        "",
        "The pages that had a skip, read again "
        f'{REPAIR_RUNS} times, with a lost beginning put back. "In order" '
        "is the share of the drawn words the text holds in their order.",
        "",
        "| Page | Run | Marked | Changed | In order before | After | Words "
        "repeated | Starts as the page does |",
        "|---|---|---|---|---|---|---|---|",
    ]
    for r in sorted(rows, key=lambda x: (x["id"], x["layout"], x["run"])):
        lines.append(
            f"| {r['id']} {r['layout']} | {r['run']} | "
            f"{'yes' if r['marked'] else 'no'} | "
            f"{'yes' if r['changed'] else 'no'} | {r['before']:.2f} | "
            f"{r['after']:.2f} | {r['repeats']} | "
            f"{'yes' if r['starts'] else 'no'} |"
        )
    return lines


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
        flagged = [r for r in rows if r["top_missing"] >= config.OCR_TOP_LINES]
        hit = sum(r["skip"] for r in flagged)
        lines += [
            "",
            "## A second look at the top of the page",
            "",
            f"The top {round(config.OCR_TOP_SHARE * 100)}% read by "
            "itself; a page is flagged when "
            f"{config.OCR_TOP_LINES} of its lines or more are not in the "
            "page's text.",
            "",
            "| Pages | Count | Flagged |",
            "|---|---|---|",
            f"| with a skip | {len(skipped)} | {hit} |",
            f"| read whole | {len(whole)} | {len(flagged) - hit} |",
        ]
    if rows and "marked" in rows[0]:
        lines += marked_lines(rows)
    if LONG_PATH.exists():
        lines += long_lines(json.loads(LONG_PATH.read_text("utf-8")))
    if REPAIR_PATH.exists():
        lines += repair_lines(json.loads(REPAIR_PATH.read_text("utf-8")))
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
    cli.add_argument("command", choices=("read", "repair", "report"))
    cli.add_argument("--long", action="store_true", help="the joined CVs")
    args = cli.parse_args(argv)
    if args.command == "read":
        read(ocr.recognise_page, args.long)
        ocr.unload_model()
        return 0
    if args.command == "repair":
        repair(ocr.recognise_page)
        ocr.unload_model()
        return 0
    rows = json.loads(PAGES_PATH.read_text(encoding="utf-8"))
    text = report(rows)
    REPORT_PATH.write_text(text, encoding="utf-8")
    print(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
