"""Reading and identity on pages that are not clean: skew, noise, rules, shade.

Every earlier measurement of reading, column finding and identity separation
drew clean pages: straight, one font, a white strip between the columns. A
real scan is not that. This module draws made-up CVs with the faults a scan
or a designed page has and measures what the application does with them
(`ocr.read_cv`, the pipeline of `POST /cvs/file`), then what the identity
separation leaves of the text that came out.

Layouts: `single`, `double` (two equal columns) and `sidebar` (a narrow
column of contacts beside the wide one). Conditions, each applied to the
drawn page:

- `clean`: no change, the reference;
- `tilt1`, `tilt3`: the page turned by 1 and by 3 degrees;
- `noisy`: blur and noise as a scan makes (`ocr_cases.scan_effect`);
- `lowres50`, `lowres35`: the page made 50% and 35% as large, then enlarged;
- `footer`: a full-width line (name, e-mail, page) at the foot of every page,
  over a rule;
- `rule`: a black vertical rule between the columns (two column layouts);
- `shade`: a grey ground behind the second or the side column (two column
  layouts);
- `lato`, `serif`, `mono`, `small`: another typeface or a smaller size.

Each CV is a made-up person with a name, an e-mail address, a phone number
and a street, drawn on the page (in the side column of `sidebar`, at the top
of the others, and in the footer of `footer`). Measured for each: whether
the application finds the columns, the share of the drawn words the text
holds, repeats and lost duty lines, whether the CV is marked partly read,
the seconds, and the identity separation of the text (`identity_unseen`'s
judge, the identity given and guessed; no tagger) counting the values left
and the values the model did not read letter for letter.

Expectations, written on 2026-12-02 before any page was read:

- Columns: found on 95 in 100 or more two column pages of `clean`, `noisy`,
  `lowres50`, `shade` and the typefaces; found on fewer than half of the
  pages of `rule` and of `footer` (a rule or a footer puts ink in the blank
  strip the finder looks for) and of `tilt3`; on no page of `single` or
  `sidebar` under any condition.
- Reading: the share of words held is 0.95 or more on `clean`, `tilt1`,
  `noisy` and the typefaces; lower on `lowres35` and `tilt3`, which is
  where the text gets lost, by 0.05 or more against `clean`.
- Where two columns are not found (`rule`, `footer`, `tilt3`) the whole
  page is read, and some pages hold a part twice or lose a duty line, as
  every earlier measurement of whole readings of two columns showed (22 of
  151 pages wrote a part twice).
- Identity, given or guessed: no e-mail, phone or street left on any page
  whose value the model read letter for letter, under every condition,
  footer included; a name left is held back as uncertain or does not occur.
  Values not read letter for letter are counted apart, with the number that
  still have something close in the text.
- Clean pages as measured here match the earlier ones: words held 0.97 or
  more, no part twice.

Result of 2026-12-02 (111 CVs, 3 of each layout and condition; the
expectations that held, and those that did not):

- Held: columns found on all two column pages of `clean`, `noisy`,
  `lowres50`, `shade` and the typefaces and on none of `single` and
  `sidebar`; none found with a rule (0 of 3); identity: no e-mail, phone or
  street left on any CV, given or guessed, in 111 CVs.
- Missed: `footer` was not found as expected (0 of 3) but `tilt3` was found
  on 3 of 3, and the finder also found `lowres35`; words held were 1.000 on
  `tilt3` and `lowres35` (0.05 lower was expected), so the faults this set
  draws did not lose text. The pages are one page, short and clear, which
  is why: a real scan is worse.
- Where it did lose: a two column page with a footer (columns not found,
  the page read whole): words held 0.959, one CV with a part twice (75
  words, 12 duty lines added, 3 lost); and on every layout the model left
  the footer line itself unread on 5 of 9 pages. The finder now cuts a
  footer off and reads it as a piece (`page_columns.footer_start`): the
  same pages hold 1.000, nothing twice. A sidebar page with a footer is now
  read beside its narrow column too (16.5 s a page, not 7.9; 3 of 3 marked
  read in part, the footer words came back from the halves).
- Not helped: a black rule between the columns (no columns found; this set
  read it whole with 1.000 and two words twice on two pages); one tilted
  single page took 95 s and was marked read in part; `mono` misread one
  value on two CVs (counted apart; no close value was left).
- Pages that are not footers read the same words before and after the
  change (0 of 102 differ), and the 772 pages of the earlier column layouts
  are found the same.

Steps: `task eval-ocr-degraded -- find` (no model: columns on every drawn
page), `-- read` (needs `task up` and the GPU, progress lines for `task
follow`), `-- report` writes `eval/results/ocr_degraded.md`. The pages are
made again from seeds, so nothing needs to be kept in git.

What this does not do: use a real scan (these are drawn pages with the
faults put on them), skew only part of a page, curve a page (a photographed
book), draw tables or graphics, or measure the model's own mistakes in a
sentence beyond the shares counted here.
"""

import argparse
import contextlib
import json
import sys
import time
from collections import Counter
from collections.abc import Callable, Iterator
from pathlib import Path

from PIL import Image, ImageChops, ImageDraw

from eval import (
    format_pdf,
    identity_unseen_ocr,
    ocr_cases,
    ocr_columns,
    ocr_repeat,
    ocr_skip,
    progress,
)
from eval import identity_unseen as unseen
from src.knowledge import ocr

HERE = Path(__file__).parent
WORK = HERE.parent / "data" / "ocr-degraded"
FOUND_PATH = WORK / "found.json"
READ_PATH = WORK / "read.json"
# The first reading, before the finder cut a footer off.
BEFORE_PATH = WORK / "read_before.json"
REPORT_PATH = HERE / "results" / "ocr_degraded.md"
LAYOUTS = ("single", "double", "sidebar")
CONDITIONS = (
    "clean",
    "tilt1",
    "tilt3",
    "noisy",
    "lowres50",
    "lowres35",
    "footer",
    "rule",
    "shade",
    "lato",
    "serif",
    "mono",
    "small",
)
TWO_COLUMN_ONLY = ("rule", "shade")
SEEDS = 3
BODY_LINES = 36
# Short enough for the side column (18 characters a line) to hold whole.
PEOPLE = (
    (
        "Mira Calloway",
        "mira.c@example.org",
        "+44 7700 900123",
        "27 Fernbrook Lane",
    ),
    (
        "Tomas Vickers",
        "tv99@example.net",
        "+44 7700 900456",
        "9 Larkhall Road",
    ),
    (
        "Selin Orhanlar",
        "selin.o@example.io",
        "+44 7700 900789",
        "41 Quarry Street",
    ),
)
FIELDS = ("name", "email", "phone", "address")
# The place of the rule and the shade for a layout: the border between the
# columns, in pixels.
BORDER = {"double": ocr_cases.PAGE_SIZE[0] // 2, "sidebar": 335}
GREY = 210
FONTS = {
    "lato": ("/usr/share/fonts/truetype/lato/Lato-Medium.ttf", 22),
    "serif": ("/usr/share/fonts/truetype/dejavu/DejaVuSerif.ttf", 18),
    "mono": ("/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf", 16),
    "small": (ocr_cases.FONT_PATHS[0], 16),
}
FOOT = ocr_cases.PAGE_SIZE[1] - 110


def person(seed: int) -> dict:
    """The made-up identity of a seed."""
    name, email, phone, address = PEOPLE[seed % len(PEOPLE)]
    return {"name": name, "email": email, "phone": phone, "address": address}


def body(seed: int) -> str:
    """The made-up career of a seed: a summary and a few jobs."""
    text = ocr_repeat.one_person(seed, False)
    return "\n".join(text.split("\n")[:BODY_LINES])


def side_column(who: dict) -> tuple[str, ...]:
    """The narrow column: the contacts, then a few skills."""
    contacts = (who["name"], who["email"], who["phone"], who["address"])
    return (*contacts, "", *ocr_columns.SIDE_LINES[7:])


@contextlib.contextmanager
def typeface(condition: str) -> Iterator[None]:
    """Draw with another font and size while the block runs."""
    if condition not in FONTS:
        yield
        return
    path, size = FONTS[condition]
    saved = (ocr_cases.FONT_PATHS, format_pdf.FONT_SIZE, ocr_columns.STEP)
    ocr_cases.FONT_PATHS = (path,)
    format_pdf.FONT_SIZE = size
    ocr_columns.STEP = int(size * 1.7)
    try:
        yield
    finally:
        ocr_cases.FONT_PATHS, format_pdf.FONT_SIZE, ocr_columns.STEP = saved


def drawn_pages(
    layout: str, condition: str, seed: int
) -> list[tuple[Image.Image, str]]:
    """Draw a CV in a layout and typeface: each page with its words."""
    who = person(seed)
    with typeface(condition):
        if layout == "sidebar":
            return ocr_columns.draw_sidebar(body(seed), side_column(who))
        head = f"{who['name']}\n{who['email']} | {who['phone']}\n"
        head += f"{who['address']}, Leeds\n\n"
        return ocr_columns.drawn(head + body(seed), layout)


def foot(image: Image.Image, who: dict, number: int) -> str:
    """Draw a full-width footer with a rule over it; return its words."""
    draw = ImageDraw.Draw(image)
    line = f"{who['name']} | {who['email']} | CV page {number}"
    draw.line([(60, FOOT - 14), (image.size[0] - 60, FOOT - 14)], fill="black")
    draw.text(
        (ocr_cases.MARGIN, FOOT),
        line,
        fill="black",
        font=ocr_cases.load_font(22),
    )
    return line


def tilted(image: Image.Image, angle: float, seed: int) -> Image.Image:
    """Turn the page by an angle, to the left or the right by the seed."""
    sign = 1 if seed % 2 == 0 else -1
    return image.rotate(
        sign * angle, fillcolor="white", resample=Image.BICUBIC
    )


def smaller(image: Image.Image, share: float) -> Image.Image:
    """Make the page `share` as large, then as large as it was."""
    width, height = image.size
    small = image.resize(
        (int(width * share), int(height * share)), Image.LANCZOS
    )
    return small.resize((width, height), Image.BICUBIC)


def ruled(image: Image.Image, layout: str) -> Image.Image:
    """Draw a black vertical rule between the columns."""
    x = BORDER[layout]
    ImageDraw.Draw(image).line(
        [(x, 60), (x, image.size[1] - 60)], fill="black", width=3
    )
    return image


def shaded(image: Image.Image, layout: str) -> Image.Image:
    """Put a grey ground behind the second column (behind the side one)."""
    x = BORDER[layout]
    width, height = image.size
    ground = Image.new("RGB", image.size, "white")
    box = (0, 0, x, height) if layout == "sidebar" else (x, 0, width, height)
    ImageDraw.Draw(ground).rectangle(box, fill=(GREY, GREY, GREY))
    return ImageChops.darker(image, ground)


def degrade(
    image: Image.Image, layout: str, condition: str, seed: int
) -> Image.Image:
    """Apply a condition's fault to a drawn page."""
    if condition == "tilt1":
        return tilted(image, 1.0, seed)
    if condition == "tilt3":
        return tilted(image, 3.0, seed)
    if condition == "noisy":
        return ocr_cases.scan_effect(image, seed, tilt=0.0)
    if condition == "lowres50":
        return smaller(image, 0.5)
    if condition == "lowres35":
        return smaller(image, 0.35)
    if condition == "rule":
        return ruled(image, layout)
    if condition == "shade":
        return shaded(image, layout)
    return image


def document(layout: str, condition: str, seed: int) -> dict:
    """Draw one CV: its PDF, the words drawn and the identity in it."""
    who = person(seed)
    images, words = [], []
    for number, (image, page_words) in enumerate(
        drawn_pages(layout, condition, seed), 1
    ):
        extra = foot(image, who, number) if condition == "footer" else ""
        images.append(degrade(image, layout, condition, seed))
        words.append(f"{page_words}\n{extra}".strip())
    return {
        "pdf": ocr_columns.pdf_of(images),
        "drawn": "\n".join(words),
        "pages": len(images),
        "who": who,
    }


def cases() -> list[tuple[str, str, int]]:
    """Every layout, condition and seed that is drawn."""
    return [
        (layout, condition, seed)
        for layout in LAYOUTS
        for condition in CONDITIONS
        for seed in range(SEEDS)
        if layout != "single" or condition not in TWO_COLUMN_ONLY
    ]


def wants_columns(layout: str, page: int) -> bool:
    """Tell whether the application should cut a page of the layout."""
    return layout == "double"


def find() -> list[dict]:
    """Look for columns on every drawn page; no model."""
    WORK.mkdir(parents=True, exist_ok=True)
    rows = []
    todo = cases()
    started = time.monotonic()
    for done, (layout, condition, seed) in enumerate(todo, 1):
        doc = document(layout, condition, seed)
        for page, png in enumerate(ocr.load_pages(doc["pdf"]), 1):
            rows.append(
                {
                    "layout": layout,
                    "condition": condition,
                    "seed": seed,
                    "page": page,
                    "wanted": wants_columns(layout, page),
                    "found": ocr_columns.columns_of(png) is not None,
                    "narrow": ocr.narrow_column(png) is not None,
                }
            )
        progress.show("ocr degraded find", done, len(todo), started)
    FOUND_PATH.write_text(json.dumps(rows), encoding="utf-8")
    return rows


def read(reader: Callable[[bytes], ocr.OcrResult]) -> list[dict]:
    """Read every drawn document as the application does."""
    WORK.mkdir(parents=True, exist_ok=True)
    rows = []
    todo = cases()
    started = time.monotonic()
    for done, (layout, condition, seed) in enumerate(todo, 1):
        doc = document(layout, condition, seed)
        row = {"layout": layout, "condition": condition, "seed": seed}
        row |= {
            "drawn": doc["drawn"],
            "who": doc["who"],
            "pages": doc["pages"],
        }
        begun = time.monotonic()
        try:
            result = reader(doc["pdf"])
            row |= {"ocr": result.text, "partly": result.partly_read}
        except ocr.OcrError:
            row |= {"ocr": None, "partly": False}
        row["seconds"] = round(time.monotonic() - begun, 1)
        rows.append(row)
        READ_PATH.write_text(
            json.dumps(rows, ensure_ascii=False), encoding="utf-8"
        )
        progress.show("ocr degraded read", done, len(todo), started)
    return rows


def no_tags(_: str) -> list[dict]:
    """The tagger is off in the application by default: it finds nothing."""
    return []


def identity_counts(rows: list[dict]) -> dict[tuple, Counter]:
    """Judge the separation of every read text, by layout and condition."""
    by: dict[tuple, Counter] = {}
    for row in rows:
        counts = by.setdefault((row["layout"], row["condition"]), Counter())
        if row["ocr"] is None:
            counts["not read"] += 1
            continue
        # Judged against the text that came out, as `identity_unseen_ocr`
        # does: a value the model did not read is counted apart.
        seen = {
            "id": "",
            **row["who"],
            "others": [],
            "dates": [],
            "text": row["ocr"],
        }
        contents = unseen.separate_all(seen, no_tags)
        counts += unseen.judge(seen, contents)
        asked = {**seen, "text": row["drawn"], "ocr": row["ocr"]}
        counts += identity_unseen_ocr.misread(asked, contents)
        counts["cvs read"] += 1
    return by


def found_table(rows: list[dict]) -> list[str]:
    """Columns found by layout and condition, on pages that have them."""
    lines = [
        "| Layout | Condition | Pages | Found | Of those that should be |",
        "|---|---|---|---|---|",
    ]
    for layout in LAYOUTS:
        for condition in CONDITIONS:
            mine = [
                r
                for r in rows
                if r["layout"] == layout and r["condition"] == condition
            ]
            if not mine:
                continue
            wanted = [r for r in mine if r["wanted"]]
            lines.append(
                f"| {layout} | {condition} | {len(mine)} | "
                f"{sum(r['found'] for r in mine)} | "
                f"{sum(r['found'] for r in wanted)} of {len(wanted)} |"
            )
    return lines


def read_table(
    rows: list[dict], only: tuple[str, ...] = CONDITIONS
) -> list[str]:
    """Words held, repeats, lost duties, marks and seconds by condition."""
    lines = [
        "| Layout | Condition | CVs | No answer | Words held, lowest "
        "| Words held, mean | With a part twice | Duty lines lost (CVs) "
        "| Marked partly read | Seconds, mean |",
        "|---|---|---|---|---|---|---|---|---|---|",
    ]
    for layout in LAYOUTS:
        for condition in only:
            mine = [
                r
                for r in rows
                if r["layout"] == layout and r["condition"] == condition
            ]
            got = [r for r in mine if r["ocr"] is not None]
            if not mine:
                continue
            held = [ocr_skip.words_held(r["drawn"], r["ocr"]) for r in got]
            twice = sum(
                ocr_repeat.counted(r["drawn"], r["ocr"])["again"]
                >= ocr_repeat.WRITTEN_AGAIN
                for r in got
            )
            lost = [
                ocr_columns.duty_lines(r["drawn"], r["ocr"])[1] for r in got
            ]
            lines.append(
                f"| {layout} | {condition} | {len(mine)} | "
                f"{len(mine) - len(got)} | {min(held, default=0):.3f} | "
                f"{sum(held) / len(held) if held else 0:.3f} | {twice} | "
                f"{sum(lost)} ({sum(n > 0 for n in lost)}) | "
                f"{sum(r['partly'] for r in got)} | "
                f"{sum(r['seconds'] for r in mine) / len(mine):.1f} |"
            )
    return lines


def identity_table(rows: list[dict]) -> list[str]:
    """Values left, by path, layout and condition; counts only."""
    lines = [
        "| Layout | Condition | CVs | given: name / email / phone / street "
        "left | guessed: email / phone / street left | name left, held back "
        "(guessed) | Values not read letter for letter (close one left) |",
        "|---|---|---|---|---|---|---|",
    ]
    for (layout, condition), c in identity_counts(rows).items():
        misread = sum(c[f"misread {f}"] for f in identity_unseen_ocr.FIELDS)
        close = sum(v for k, v in c.items() if k.endswith("close one left"))
        lines.append(
            f"| {layout} | {condition} | {c['cvs read']} | "
            f"{c['given: name left']} / {c['given: email left']} / "
            f"{c['given: phone left']} / {c['given: address left']} | "
            f"{c['guessed: email left']} / {c['guessed: phone left']} / "
            f"{c['guessed: address left']} | "
            f"{c['guessed: name left, held back']} | {misread} ({close}) |"
        )
    return lines


def before_lines(before: list[dict] | None) -> list[str]:
    """The footer rows of the first reading, before the footer was cut off."""
    if not before:
        return []
    return [
        "## The footer pages before the footer was cut off",
        "",
        "The first reading of the same pages, when a page with a footer was "
        "read whole (no columns found).",
        "",
        *read_table(before, ("footer",)),
        "",
    ]


def report(
    found: list[dict], rows: list[dict], before: list[dict] | None = None
) -> str:
    """Write the report: columns, reading and identity; counts only."""
    lines = [
        "# Reading and identity on degraded pages",
        "",
        "`eval/ocr_degraded.py`, made-up CVs drawn with the faults of the "
        "module's list; the expectations were written before any page was "
        "read and are in the module.",
        "",
        "## Columns found (no model)",
        "",
        *found_table(found),
        "",
        "## Reading as the application does it",
        "",
        *read_table(rows),
        "",
        *before_lines(before),
        "## Identity separation on the text that came out",
        "",
        "Values the model read letter for letter are judged as in "
        "`identity_unseen_ocr`; the tagger is off, as in the application.",
        "",
        *identity_table(rows),
        "",
        "## Limits",
        "",
        "- Three CVs a cell and one short page each: a cell of 3 is a "
        "direction, not a rate. Nothing here says a real scan is read "
        "well.",
        "- The faults are put on a clean drawing; a photographed or "
        "curved page, a coloured page and a table are not drawn.",
        "- Names and values are made up; a value changed past recognising "
        "is not seen.",
        "- A rule between columns still hides the columns from the finder; "
        "the page is read whole.",
        "",
    ]
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    """Find, read or write the report."""
    cli = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    cli.add_argument("command", choices=("find", "read", "report"))
    args = cli.parse_args(argv)
    if args.command == "find":
        find()
        return 0
    if args.command == "read":
        read(ocr.read_cv)
        ocr.unload_model()
        return 0
    found = json.loads(FOUND_PATH.read_text(encoding="utf-8"))
    rows = json.loads(READ_PATH.read_text(encoding="utf-8"))
    before = (
        json.loads(BEFORE_PATH.read_text(encoding="utf-8"))
        if BEFORE_PATH.exists()
        else None
    )
    text = report(found, rows, before)
    REPORT_PATH.write_text(text, encoding="utf-8")
    print(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
