"""Rows with a part far from the rest are joined in a copy; no model."""

import pytest
from PIL import Image, ImageDraw

from src.knowledge import ocr, page_rows

WIDTH, HEIGHT = 1000, 600
ROW, STEP = 20, 30
ROOM = round(ROW * page_rows.ROOM)
# Where a body line of a page with a column of dates starts.
BODY = 220


def page_of(rows: list[list[tuple[int, int]]], blank: int = 0) -> Image.Image:
    """A page with a black box for every (start, width) of every row.

    Args:
        rows: The boxes of each row, from the top.
        blank: Empty rows left between two rows.
    """
    page = Image.new("RGB", (WIDTH, HEIGHT), "white")
    draw = ImageDraw.Draw(page)
    for number, boxes in enumerate(rows):
        top = 40 + STEP * number * (1 + blank)
        for start, width in boxes:
            draw.rectangle(
                (start, top, start + width - 1, top + ROW - 1), "black"
            )
    return page


def sides(page: Image.Image) -> list[str]:
    return [move.side for _, move in page_rows.moves_of(page)]


def ink_between(page: Image.Image, top: int) -> tuple[int, int]:
    box = page_rows.page_columns.ink_of(page.crop((0, top, WIDTH, top + ROW)))
    first, _, last, _ = box.getbbox()
    return first, last


RIGHT_DATES = [[(50, 300), (800, 150)], [(50, 600)], [(50, 500)]]
LEFT_DATES = [[(50, 120), (BODY, 300)], [(BODY, 600)], [(BODY, 500)]]


def test_a_date_at_the_right_moves_to_its_line() -> None:
    joined = page_rows.joined(page_of(RIGHT_DATES))
    assert ink_between(joined, 40) == (50, 350 + ROOM + 150)


def test_a_date_at_the_left_moves_to_its_line() -> None:
    joined = page_rows.joined(page_of(LEFT_DATES))
    assert ink_between(joined, 40) == (BODY - ROOM - 120, BODY + 300)


def test_the_other_rows_stay_as_they_are() -> None:
    page = page_of(LEFT_DATES)
    joined = page_rows.joined(page)
    below = (0, 40 + STEP, WIDTH, HEIGHT)
    assert joined.crop(below).tobytes() == page.crop(below).tobytes()


def test_a_page_of_plain_lines_is_left() -> None:
    page = page_of([[(50, 300), (360, 200)], [(50, 600)]])
    assert page_rows.joined(page) is None


def test_a_part_not_at_the_edge_is_left() -> None:
    """A short end of a left column does not reach the page's edge."""
    page = page_of([[(50, 400), (600, 100)], [(50, 900)]])
    assert page_rows.joined(page) is None


def test_a_wide_part_is_left() -> None:
    assert page_rows.joined(page_of([[(50, 400), (600, 350)]])) is None


def test_three_short_parts_in_a_row_are_a_column() -> None:
    """A sidebar or a table is not written into the lines beside it."""
    row = [(50, 120), (BODY, 300)]
    assert page_rows.joined(page_of([row, row, row, row])) is None


def test_two_short_parts_in_a_row_are_moved() -> None:
    row = [(50, 120), (BODY, 300)]
    assert sides(page_of([row, row, [(BODY, 600)]])) == ["left", "left"]


def test_parts_apart_by_blank_lines_are_moved() -> None:
    row = [(50, 120), (BODY, 300)]
    assert sides(page_of([row, row, row, row], blank=1)) == ["left"] * 4


def test_a_long_left_line_keeps_the_left_side() -> None:
    """Beside a column of text a short line is not carried over."""
    page = page_of([[(50, 420)], [(50, 100), (520, 300)]], blank=1)
    assert page_rows.joined(page) is None


def test_an_empty_page_is_left() -> None:
    assert page_rows.joined(Image.new("RGB", (WIDTH, HEIGHT), "white")) is None


def test_rows_parted_twice_move_nothing() -> None:
    """Three columns, or a table, in rows that follow each other."""
    row = [(50, 120), (400, 200), (800, 150)]
    assert page_rows.joined(page_of([row, row])) is None


def test_a_row_parted_twice_is_left() -> None:
    """A city between a title and its dates."""
    page = page_of([[(50, 200), (400, 100), (800, 150)], [(50, 900)]], blank=1)
    assert page_rows.joined(page) is None


@pytest.mark.parametrize("side", ["left", "right"])
def test_a_sidebar_beside_blank_lines_is_left(side: str) -> None:
    """Its lines run on where the text beside it has none."""
    near, far = (50, 120), (BODY, 600)
    if side == "right":
        near, far = (800, 150), (50, 600)
    rows = [[near, far], [near], [near], [near, far]]
    assert page_rows.joined(page_of(rows)) is None


def test_a_right_sidebar_of_uneven_lines_is_left() -> None:
    """Only its longest line reaches the page's edge."""
    main = (50, 500)
    rows = [[main, (800, 90)], [main, (800, 150)], [main, (800, 60)]]
    assert page_rows.joined(page_of(rows)) is None


def test_a_page_with_parted_rows_has_a_copy() -> None:
    page = ocr.to_png(page_of(RIGHT_DATES))
    assert ocr.joined_copy(page) not in (None, page)


def test_a_page_with_nothing_to_join_has_none() -> None:
    assert ocr.joined_copy(ocr.to_png(page_of([[(50, 600)]]))) is None


def test_a_page_of_columns_has_no_copy() -> None:
    """Joined whole, one column was written into the other."""
    page = ocr.to_png(page_of([[(50, 420), (530, 420)]] * 12))
    assert len(ocr.column_pieces(page)) > 1
    assert ocr.joined_copy(page) is None
