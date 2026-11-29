"""Could a part written twice be noticed, where it was not prevented.

Columns are not found on every page, and such a page is read whole. This
module tries three ways to tell, from what the application has (the page
image and the text), that a reading holds a part twice. The readings are the
whole ones kept by `ocr_repeat`, where the drawn text says which pages do.

- A, the text alone: some run of `RUN` words stands in it twice.
- B, the image and the text: the text has `OVER` times the characters the
  page's ink has room for. How many characters a pixel of text width holds is
  taken from the one page CVs, none of which was read with a part twice.
- C, a second reading: the page is read again in two halves, and the first
  text holds `ocr_repeat.WRITTEN_AGAIN` words or more beyond the second.

Expectations, written on 2026-11-29 before the first count, with those
values: A catches 80 in 100 of the pages with a part twice and flags more
than 5 in 100 of the others, since people repeat lines; B catches only the
large repeats and flags fewer than 5 in 100; C catches 80 in 100 and flags
fewer than 5 in 100.

Steps: `task eval-ocr-detect -- read` (the second readings; needs `task up`
and the GPU, about half an hour), `-- report` writes
`eval/results/ocr_detect.md` (counts, no text).

What this does not do: change the application, or say how a way holds on
real scans.
"""

import argparse
import io
import json
import statistics
import sys
import time
from collections import Counter
from collections.abc import Callable
from pathlib import Path

from PIL import Image

from eval import format_pdf, ocr_repeat, ocr_skip, progress
from src.knowledge import ocr, page_columns

HERE = Path(__file__).parent
WORK = HERE.parent / "data" / "ocr-repeat"
SECOND_PATH = WORK / "second.json"
REPORT_PATH = HERE / "results" / "ocr_detect.md"
RUN = 12
OVER = 1.2
# Ink further apart on a row than this many row heights is another stretch
# of text (the other column), not a space between words.
GAP = 2.0


def twice_in_text(text: str) -> bool:
    """A: tell whether a run of `RUN` words stands in the text twice."""
    words = ocr_skip.tokens(text)
    seen = set()
    for start in range(len(words) - RUN + 1):
        run = tuple(words[start : start + RUN])
        if run in seen:
            return True
        seen.add(run)
    return False


def text_room(page: Image.Image) -> float:
    """The width of the text on a page, in heights of its lines."""
    ink = page_columns.ink_of(page)
    rows = [
        ink.crop((0, y, ink.width, y + 1)).getbbox() is not None
        for y in range(ink.height)
    ]
    total = 0.0
    start = None
    for y, inked in enumerate([*rows, False]):
        if inked and start is None:
            start = y
        elif not inked and start is not None:
            total += run_width(ink.crop((0, start, ink.width, y))) / (
                y - start
            )
            start = None
    return total


def run_width(line: Image.Image) -> int:
    """The pixels of a row of text, wide gaps left out."""
    used = [
        line.crop((x, 0, x + 1, line.height)).getbbox() is not None
        for x in range(line.width)
    ]
    width, last = 0, None
    for x, inked in enumerate(used):
        if inked:
            near = last is not None and x - last <= GAP * line.height
            width += x - last if near else 1
            last = x
    return width


def beyond(first: str, second: str) -> bool:
    """C: tell whether the first reading holds clearly more than the other."""
    more = Counter(ocr_skip.tokens(first)) - Counter(ocr_skip.tokens(second))
    return more.total() >= ocr_repeat.WRITTEN_AGAIN


def readings() -> list[dict]:
    """The whole readings with their page's document."""
    texts = {
        (name, key, layout): text
        for name, key, layout, text in (
            ocr_repeat.jobs() + ocr_repeat.trial_sources()
        )
    }
    rows = []
    for path in (ocr_repeat.PAGES_PATH, ocr_repeat.TRIALS_PATH):
        for row in json.loads(path.read_text(encoding="utf-8")):
            # A page that was read in halves is no whole reading.
            if row["failed"] or row["halved"]:
                continue
            source = texts[(row["set"], row["id"], row["layout"])]
            rows.append({**row, "source": source})
    return rows


def checked(rows: list[dict]) -> list[dict]:
    """The readings a second reading is made of: every page of two columns."""
    return [r for r in rows if r["layout"] == "double"]


def png_of(row: dict, drawn: dict[tuple, list[bytes]]) -> bytes:
    """The page image of a reading, drawn once for each document."""
    key = (row["source"], row["layout"])
    if key not in drawn:
        drawn[key] = ocr.load_pages(
            format_pdf.make_pdf(row["source"], row["layout"])
        )
    return drawn[key][row["page"] - 1]


def read(reader: Callable[[bytes], str]) -> list[dict]:
    """Read the pages again in halves and measure their ink."""
    rows = checked(readings())
    drawn: dict[tuple, list[bytes]] = {}
    out = []
    started = time.monotonic()
    for done, row in enumerate(rows, 1):
        png = png_of(row, drawn)
        try:
            second = "\n".join(reader(half) for half in ocr.halves(png))
        except ocr.OcrError:
            second = None
        out.append(
            {k: row[k] for k in ("set", "id", "layout", "page")}
            | {"second": second}
        )
        SECOND_PATH.write_text(json.dumps(out), encoding="utf-8")
        progress.show("ocr detect", done, len(rows), started)
    return out


def judged(rows: list[dict], seconds: dict[tuple, str | None]) -> list[dict]:
    """What each way says of each whole reading."""
    drawn: dict[tuple, list[bytes]] = {}
    room = []
    for row in rows:
        with Image.open(io.BytesIO(png_of(row, drawn))) as page:
            room.append(text_room(page))
    per = statistics.median(
        len(r["text"]) / space
        for r, space in zip(rows, room, strict=True)
        if r["set"] == "one page" and space
    )
    out = []
    for row, space in zip(rows, room, strict=True):
        key = (row["set"], row["id"], row["layout"], row["page"])
        second = seconds.get(key)
        out.append(
            {
                "twice": ocr_repeat.twice(row),
                "layout": row["layout"],
                "A": twice_in_text(row["text"]),
                "B": len(row["text"]) > OVER * per * space,
                "C": beyond(row["text"], second) if second else None,
            }
        )
    return out


def report(rows: list[dict]) -> str:
    """Write what each way catches and what it flags wrongly."""
    lines = [
        "# OCR: can a part written twice be noticed",
        "",
        f"`eval/ocr_detect.py`, {len(rows)} whole readings of made-up CVs. "
        "The ways, their values and the expectations are in the module and "
        "were written before the first count.",
        "",
        "| Way | Pages judged | With a part twice | Caught | Without | "
        "Flagged wrongly |",
        "|---|---|---|---|---|---|",
    ]
    names = {
        "A": f"A: a run of {RUN} words twice in the text",
        "B": f"B: {OVER} times the characters the ink has room for",
        "C": "C: more words than a second reading in halves",
        "AC": "A and C: suspected by A, confirmed by C",
    }
    for way, name in names.items():
        if way == "AC":
            mine = [r for r in rows if r["C"] is not None]
            said = [r["A"] and r["C"] for r in mine]
        else:
            mine = [r for r in rows if r[way] is not None]
            said = [r[way] for r in mine]
        bad = [s for r, s in zip(mine, said, strict=True) if r["twice"]]
        good = [s for r, s in zip(mine, said, strict=True) if not r["twice"]]
        lines.append(
            f"| {name} | {len(mine)} | {len(bad)} | {sum(bad)} | "
            f"{len(good)} | {sum(good)} |"
        )
    lines += [
        "",
        "## Limits",
        "",
        "- Made-up CVs, one font, a clean render; the pages with a part "
        "twice are few and alike.",
        "- C was measured on pages of two columns only and costs two reads "
        "a page.",
        "",
    ]
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    """Make the second readings or write the report."""
    cli = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    cli.add_argument("command", choices=("read", "report"))
    args = cli.parse_args(argv)
    if args.command == "read":
        read(ocr.recognise_page)
        ocr.unload_model()
        return 0
    seconds = {
        (r["set"], r["id"], r["layout"], r["page"]): r["second"]
        for r in json.loads(SECOND_PATH.read_text(encoding="utf-8"))
    }
    text = report(judged(readings(), seconds))
    REPORT_PATH.write_text(text, encoding="utf-8")
    print(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
