"""Bring the parts of a row together in a copy of a page.

A job's dates often stand apart from its line, at the right edge or in a
column of their own at the left. Read like that, the model wrote the dates
of a whole page after all its jobs (right edge: 578 of 744 jobs could not be
given their years), or left a date out with no error (left, on pages of one
to three jobs; measured 2026-12-01, `eval/ocr_dates.py`). With the gap
closed the same line is read as one. This module moves the short part of
such a row next to the rest of it. It is geometry only: it knows no words,
so it cannot tell a date from any other short part.

The joined page is never the page the application reads. Read in place of
the page it did harm where it changed nothing: the model read an untouched
header otherwise, and identity values found on the page as drawn were no
longer found (2026-12-01). It is read only as a guide to which line a date
belongs to (`date_places.py`); the text of the page as drawn is kept.

The rule: a row of text whose widest blank is at least `GAP` times the
page's usual row height, with a part of at most `SHORT` of the width on one
side of it that stands at that edge of the page's text. The short part is
moved to `ROOM` row heights from the rest.

Rows following each other with two such blanks or more are three columns or
a table, and then nothing on the page is moved. Two other things say a side
holds a column and not dates, and then no row is moved on it: more than
`RUN` rows following each other with no blank line between that have a short
part there or lie wholly there (a sidebar, a table); and, on the left, a line
longer than `SHORT` that ends before the other parts begin (a column of
text). A row parted twice or more is left too: with a city between a title
and its dates, moving the date lost every date of a page.

What it does not do: part columns (`page_columns.py`; a page of columns is
not joined), or see a rule, a shade or a skewed scan. A list of dated lines
with nothing between them (three degrees in a row) is taken for a column and
left as it is.
"""

from dataclasses import dataclass
from statistics import median

from PIL import Image

from src.knowledge import page_columns

# The blank that parts two things, in row heights, so it does not depend on
# how wide the piece is. The spaces of a line are about a third of one; four
# spaces before an inline date, which is read well, about 1.35; the blank a
# date column left before its job was 1.8 or more. A share of the width was
# tried first and moved inline dates on the narrow pieces of a column page.
GAP = 1.6
# What is left between the moved part and the rest, in row heights: about
# two and a half spaces. At 1.35 two pages of month dates still stood as a
# column and were written as a table with the end dates left out; 0.6, 0.9
# and 1.1 read them whole (2026-12-01, three pages).
ROOM = 0.9
# The widest part that is moved; a date with month names takes under 20 in
# 100 of a page.
SHORT = 0.25
# Rows in a row that may have a short part on one side; more are a column.
RUN = 2
# Two rows follow each other when the blank between them is at most this
# many times the upper row's height; a blank line leaves more than twice.
LEADING = 1.2


@dataclass(frozen=True)
class Row:
    """A row of text: its lines of pixels and the columns that hold ink."""

    top: int
    bottom: int
    first: int
    last: int
    # The blanks inside the row, as (first column, column after it).
    blanks: tuple[tuple[int, int], ...]

    @property
    def blank(self) -> tuple[int, int]:
        """The widest blank inside the row; empty when there is none."""
        return max(self.blanks, key=lambda b: b[1] - b[0], default=(0, 0))


@dataclass(frozen=True)
class Move:
    """A short part of a row and where it goes."""

    side: str
    first: int
    last: int
    to: int
    # Where the rest of the row begins ("left") or ends ("right").
    rest: int


def rows_of(ink: Image.Image) -> list[Row]:
    """The rows of text of a page, from the top."""
    found, start = [], None
    for y, inked in enumerate([*page_columns.inked_rows(ink), 0]):
        if inked and start is None:
            start = y
        elif not inked and start is not None:
            found.append(row_between(ink, start, y))
            start = None
    return found


def row_between(ink: Image.Image, top: int, bottom: int) -> Row:
    """The row between two lines of pixels."""
    inked = ink.crop((0, top, ink.width, bottom)).getprojection()[0]
    xs = [x for x, on in enumerate(inked) if on]
    pairs = zip(xs, xs[1:], strict=False)
    blanks = tuple((a + 1, b) for a, b in pairs if b - a > 1)
    return Row(top, bottom, xs[0], xs[-1] + 1, blanks)


def move_of(
    row: Row, width: int, apart: float, edges: tuple[int, int]
) -> Move | None:
    """The move a row asks for, if it has a short part at an edge.

    Args:
        row: The row.
        width: The page's width in pixels.
        apart: The least blank that parts two things.
        edges: The first and last inked column of the whole page.
    """
    begin, end = row.blank
    if end - begin < apart:
        return None
    room = round(apart / GAP * ROOM)
    left, right = begin - row.first, row.last - end
    if right <= width * SHORT and right < left:
        if row.last < edges[1] - apart:
            return None
        return Move("right", end, row.last, begin + room, begin)
    if left <= width * SHORT and row.first <= edges[0] + apart:
        return Move("left", row.first, begin, end - room - left, end)
    return None


def columns_among(
    rows: list[Row], moves: list[Move | None], width: int, apart: float
) -> set[str]:
    """The sides on which a column stands, not dates.

    Every line of a sidebar counts, with or without text beside it and
    whether it reaches the page's edge or not: counting only the lines that
    would be moved broke its run and carried its lines into the text (found
    twice on 2026-12-01).
    """
    found = set()
    for side in ("left", "right"):
        mine = [m for m in moves if m is not None and m.side == side]
        if not mine:
            continue
        run, above = 0, None
        for row, move in zip(rows, moves, strict=True):
            on = run > 0 and follows(row, above)
            inside = in_zone(row, mine, apart) or (
                move is not None and move.side == side
            )
            run = (run + 1 if on else 1) if inside else 0
            above = row
            if run > RUN:
                found.add(side)
    rest = [m.rest for m in moves if m is not None and m.side == "left"]
    if rest and any(
        long_left_line(row, min(rest), width * SHORT, apart) for row in rows
    ):
        found.add("left")
    return found


def in_zone(row: Row, moves: list[Move], apart: float) -> bool:
    """Tell whether a row has text where the short parts of a side stand.

    Either the whole row lies there or a wide blank parts some of it off
    there, whether or not it reaches the page's edge: only the longest
    lines of a column at the right do.
    """
    wide = [(a, b) for a, b in row.blanks if b - a >= apart]
    if moves[0].side == "right":
        zone = min(m.first for m in moves) - apart
        return row.first >= zone or any(end >= zone for _, end in wide)
    zone = max(m.last for m in moves) + apart
    return row.last <= zone or any(begin <= zone for begin, _ in wide)


def long_left_line(row: Row, rest: int, short: float, apart: float) -> bool:
    """Tell whether a row holds a line of a column left of the other parts.

    Either the whole row ends before `rest` and is longer than `short`, or
    the row is parted just there with more than `short` before the blank.
    """
    begin, end = row.blank
    if row.last <= rest:
        return row.last - row.first > short
    return (
        end - begin >= apart
        and abs(end - rest) <= apart
        and begin - row.first > short
    )


def follows(row: Row, above: Row) -> bool:
    """Tell whether no blank line parts a row from the one above it."""
    return row.top - above.bottom <= (above.bottom - above.top) * LEADING


def many_parts(rows: list[Row], apart: float) -> bool:
    """Tell whether rows that follow each other are parted twice or more."""
    twice = [
        sum(end - begin >= apart for begin, end in row.blanks) > 1
        for row in rows
    ]
    return any(
        twice[n] and twice[n - 1] and follows(rows[n], rows[n - 1])
        for n in range(1, len(rows))
    )


def parted_once(row: Row, apart: float) -> bool:
    """Tell whether a row holds at most one blank that parts two things."""
    return sum(end - begin >= apart for begin, end in row.blanks) <= 1


def moves_of(page: Image.Image) -> list[tuple[Row, Move]]:
    """The rows of a page without its border that are to be joined."""
    ink = page_columns.ink_of(page)
    rows = rows_of(ink)
    if not rows:
        return []
    apart = GAP * median(row.bottom - row.top for row in rows)
    if many_parts(rows, apart):
        return []
    box = ink.getbbox()
    moves = [move_of(row, ink.width, apart, (box[0], box[2])) for row in rows]
    columns = columns_among(rows, moves, ink.width, apart)
    return [
        (row, move)
        for row, move in zip(rows, moves, strict=True)
        if move is not None
        and move.side not in columns
        and move.to >= 0
        and parted_once(row, apart)
    ]


def joined(page: Image.Image) -> Image.Image | None:
    """A copy of a page without its border, its parted rows brought together.

    Returns:
        A new image, or None when no row is to be moved.
    """
    found = moves_of(page)
    if not found:
        return None
    out = page.convert("RGB")
    for row, move in found:
        piece = out.crop((move.first, row.top, move.last, row.bottom))
        out.paste("white", (move.first, row.top, move.last, row.bottom))
        out.paste(piece, (move.to, row.top))
    return out
