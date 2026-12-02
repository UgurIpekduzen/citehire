"""Find the columns of a page image, to read them one at a time.

The OCR model writes parts of some pages of several columns twice, drops
others and sometimes gives no answer (measured 2026-11-28); read one column
at a time it did not. This module looks for a blank vertical strip and cuts
there, and looks again in every piece. It is geometry only: it knows no
words.

The rule: a strip of columns of pixels with no ink from some row to the
bottom of the page, at least `STRIP` of the width, between `LOW` and `HIGH`
of the width; the rows below the header are at least `BODY` of the inked
height; each side of the strip holds at least `SIDE` of the ink and `LINES`
lines there. What stands above is a header, cut at the next blank row and
read first.

`SIDE` is a quarter since 2026-11-29: at 8 in 100 a column of dates or of
labels beside its rows was taken for a column (11 to 15 in 100 of the ink),
which would have read every date away from its job. When in doubt a page is
read whole, as before; a narrow side column is therefore not cut either.

A page read whole can lose a narrow side column altogether (all 23 lines of a
sidebar, on 12 of 12 pages, 2026-11-29). `narrow_side` finds such a column, so
that it can be read by itself and added when the whole reading lacks it.

A full-width footer (a block at the foot of the page, parted from the rest by
a blank gap, with ink across the strip) is cut off before the strip is looked
for and read as a piece of its own, last (measured 2026-12-02: without it a
two column page with a footer was read whole).

What it does not find: columns of very unequal weight, a strip that is not
blank (a rule drawn between the columns, a shaded side column, a skewed
scan). A column of labels with long
text, holding a quarter of the ink, would still be cut.
"""

from dataclasses import dataclass

from PIL import Image

# A pixel darker than this is ink.
INK_LEVEL = 128
# Where the strip may be, and how wide at least, as shares of the width.
LOW, HIGH, STRIP = 0.20, 0.80, 0.015
# The share of the inked height the columns must fill.
BODY = 0.4
# What each side must hold: a share of the ink and a number of lines. Equal
# columns hold about half, the first cut of three a third; dates and labels
# beside their rows held 11 to 15 in 100.
SIDE, LINES = 0.25, 6
# The share of the ink a narrow side column holds at least; below it the
# strip parts a few marks from the page, not a column.
NARROW = 0.08
# A footer: the lowest block of the page, at most this share of the inked
# height, with a blank gap of at least `FOOTER_GAP` of the page's height above
# it (a blank line between paragraphs is about 3 in 100 and counts too).
# Rows closer than the gap are one block, a rule over a line of text included.
FOOTER_SHARE, FOOTER_GAP = 0.08, 0.025


@dataclass(frozen=True)
class Columns:
    """Where to cut a page: the header's height and the column's border."""

    header: int
    cut: int
    # The row where a full-width footer begins, or 0 for a page without one.
    footer: int = 0


def ink_of(page: Image.Image) -> Image.Image:
    """The page as ink on nothing: 255 where a pixel is dark, else 0."""
    return page.convert("L").point(lambda v: 255 if v < INK_LEVEL else 0)


def lowest_ink(ink: Image.Image) -> list[int]:
    """For every column of pixels, the row after its lowest ink."""
    data, width = ink.tobytes(), ink.width
    return [data[x::width].rfind(b"\xff") + 1 for x in range(width)]


def strips_of(below: list[int], width: int) -> tuple[int, list[int]]:
    """The blank strips that reach highest: their top row and their middles.

    The widest comes first. There can be several: the strip between two
    columns and the blank right of a column whose lines end early.
    """
    wide = max(round(width * STRIP), 1)
    first, last = round(width * LOW), round(width * HIGH) - wide
    if last < first:
        return 0, []
    top = min(max(below[x : x + wide]) for x in range(first, last + 1))
    runs, start = [], None
    end = last + wide
    for x in range(first, end + 1):
        blank = x < end and below[x] <= top
        if blank and start is None:
            start = x
        elif not blank and start is not None:
            if x - start >= wide:
                runs.append((start, x))
            start = None
    runs.sort(key=lambda run: run[0] - run[1])
    return top, [(start + stop) // 2 for start, stop in runs]


def inked_rows(ink: Image.Image) -> list[int]:
    """1 for every row of pixels that holds ink, else 0."""
    return ink.getprojection()[1]


def line_count(ink: Image.Image) -> int:
    """How many runs of inked rows a piece of a page holds."""
    rows = inked_rows(ink)
    return sum(
        inked and not before
        for before, inked in zip([0, *rows[:-1]], rows, strict=True)
    )


def blank_row_from(ink: Image.Image, row: int) -> int:
    """The first row at or after `row` with no ink across the page."""
    rows = inked_rows(ink)
    while row < ink.height and rows[row]:
        row += 1
    return row


def two_sides(ink: Image.Image, header: int, cut: int, share: float) -> bool:
    """Tell whether both sides of a cut hold enough to be columns."""
    sides = [
        ink.crop((0, header, cut, ink.height)),
        ink.crop((cut, header, ink.width, ink.height)),
    ]
    amounts = [side.histogram()[255] for side in sides]
    if not all(amounts) or min(amounts) < sum(amounts) * share:
        return False
    return min(line_count(side) for side in sides) >= LINES


def cut_of(ink: Image.Image, share: float) -> Columns | None:
    """Find the columns of an ink picture; the rule of the module."""
    box = ink.getbbox()
    if box is None:
        return None
    top, cuts = strips_of(lowest_ink(ink), ink.width)
    if not cuts:
        return None
    header = blank_row_from(ink, top) if top > box[1] else 0
    if box[3] - max(header, box[1]) < (box[3] - box[1]) * BODY:
        return None
    for cut in cuts:
        if two_sides(ink, header, cut, share):
            return Columns(header, cut)
    return None


def footer_start(ink: Image.Image) -> int:
    """The row a footer begins at, or 0 when the page has none.

    A footer is the lowest block of inked rows, small beside the page's
    ink, parted from the rest by a blank gap; a rule over its text belongs
    to it.
    """
    rows = inked_rows(ink)
    gap = max(round(ink.height * FOOTER_GAP), 1)
    blocks: list[list[int]] = []
    blank = gap
    for number, inked in enumerate(rows):
        if inked:
            if blank >= gap:
                blocks.append([number, number + 1])
            else:
                blocks[-1][1] = number + 1
            blank = 0
        else:
            blank += 1
    if len(blocks) < 2:
        return 0
    inked_height = blocks[-1][1] - blocks[0][0]
    start, stop = blocks[-1]
    return start if stop - start <= inked_height * FOOTER_SHARE else 0


def crosses(ink: Image.Image, start: int, cut: int) -> bool:
    """Tell whether ink runs across the cut in the rows from `start` down.

    The last lines of two columns end on each side of the strip; only a
    footer that spans the page has ink over it.
    """
    wide = max(round(ink.width * STRIP), 1)
    strip = ink.crop((cut - wide // 2, start, cut + wide // 2, ink.height))
    return strip.getbbox() is not None


def find(page: Image.Image, share: float = SIDE) -> Columns | None:
    """Say where a page's two columns are, or None for a page of one.

    A footer across the page puts ink in the strip, so the columns are looked
    for again above it; they count only when the footer spans the cut.

    Args:
        page: The page without its border.
        share: The share of the ink the lighter side holds at least.
    """
    ink = ink_of(page)
    found = cut_of(ink, share)
    if found is not None:
        return found
    start = footer_start(ink)
    if not start:
        return None
    above = cut_of(ink.crop((0, 0, ink.width, start)), share)
    if above is None or not crosses(ink, start, above.cut):
        return None
    return Columns(above.header, above.cut, start)


def pieces(page: Image.Image, columns: Columns) -> list[Image.Image]:
    """Return the header, the two sides and the footer, when there are any."""
    top, cut = columns.header, columns.cut
    end = columns.footer or page.height
    boxes = [(0, 0, page.width, top)] if top else []
    boxes += [(0, top, cut, end), (cut, top, page.width, end)]
    if columns.footer:
        boxes.append((0, columns.footer, page.width, page.height))
    return [page.crop(box) for box in boxes]


def narrow_side(page: Image.Image) -> Image.Image | None:
    """The narrow column of a page that is not cut into columns, if any."""
    if find(page) is not None:
        return None
    columns = find(page, NARROW)
    if columns is None:
        return None
    parts = pieces(page, columns)
    sides = parts[-3:-1] if columns.footer else parts[-2:]
    return min(sides, key=lambda side: ink_of(side).histogram()[255])


def all_pieces(page: Image.Image) -> list[Image.Image]:
    """A page's pieces in reading order, each cut while it holds columns.

    One cut parts three columns into one and two; the two are parted by the
    same rule. Every cut makes the pieces smaller, so it ends.
    """
    columns = find(page)
    if columns is None:
        return [page]
    return [
        small for part in pieces(page, columns) for small in all_pieces(part)
    ]
