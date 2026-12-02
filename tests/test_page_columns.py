"""Where a page is cut into columns, on pages drawn as black bars."""

import pytest
from PIL import Image, ImageDraw

from src.knowledge import page_columns

WIDTH, HEIGHT = 1000, 1400


def page(*blocks: tuple[int, int, int, int]) -> Image.Image:
    """A white page with lines of ink in each (left, top, right, bottom)."""
    image = Image.new("RGB", (WIDTH, HEIGHT), "white")
    draw = ImageDraw.Draw(image)
    for left, top, right, bottom in blocks:
        for row in range(top, bottom, 40):
            draw.rectangle((left, row, right - 1, row + 19), fill="black")
    return image


LEFT, RIGHT = (80, 80, 460, 1300), (540, 80, 920, 1300)
HEADER = (80, 80, 920, 240)


def test_two_columns_are_cut_between() -> None:
    got = page_columns.find(page(LEFT, RIGHT))
    assert got and 460 <= got.cut <= 540 and got.header == 0


def test_columns_under_a_header_are_found() -> None:
    left, right = (80, 320, 460, 1300), (540, 320, 920, 1300)
    got = page_columns.find(page(HEADER, left, right))
    assert got and 460 <= got.cut <= 540 and 220 <= got.header <= 320


def test_a_narrow_side_column_is_left_whole() -> None:
    """Its share of the ink is that of a column of dates or labels, which
    must not be cut off; read whole it lost nothing when measured.
    """
    got = page_columns.find(page((80, 80, 280, 700), (360, 80, 920, 1300)))
    assert got is None


def test_one_column_is_not_cut() -> None:
    assert page_columns.find(page((80, 80, 920, 1300))) is None


def test_short_last_lines_make_no_column() -> None:
    got = page_columns.find(page((80, 80, 920, 700), (80, 720, 300, 1300)))
    assert got is None


def test_dates_at_the_right_edge_make_no_column() -> None:
    got = page_columns.find(page((80, 80, 600, 1300), (850, 80, 920, 200)))
    assert got is None


def test_a_blank_page_is_not_cut() -> None:
    assert page_columns.find(page()) is None


def test_the_pieces_are_header_then_columns() -> None:
    left, right = (80, 320, 460, 1300), (540, 320, 920, 1300)
    image = page(HEADER, left, right)
    got = page_columns.find(image)
    parts = page_columns.pieces(image, got)
    assert [p.width for p in parts] == [WIDTH, got.cut, WIDTH - got.cut]
    assert parts[0].height == got.header
    assert parts[1].height == HEIGHT - got.header


def test_without_a_header_there_are_two_pieces() -> None:
    image = page(LEFT, RIGHT)
    got = page_columns.pieces(image, page_columns.find(image))
    assert [p.height for p in got] == [HEIGHT, HEIGHT]


def test_a_wider_blank_margin_does_not_hide_it() -> None:
    """The wide column's lines end early: the blank to its right is wider
    than the strip between the columns, and holds nothing on one side.
    """
    got = page_columns.find(page((80, 80, 280, 700), (360, 80, 640, 1300)))
    assert got and 280 <= got.cut <= 360


# Dates in a column of their own, each on the row of its job.
DATES = (80, 80, 220, 1300)
JOBS = (360, 80, 920, 1300)


def test_a_column_of_dates_is_not_cut() -> None:
    """Read by columns, every date would stand away from its job."""
    assert page_columns.find(page(DATES, JOBS)) is None


def test_three_columns_come_out_as_three() -> None:
    image = page(
        (60, 80, 300, 1300), (380, 80, 620, 1300), (700, 80, 940, 1300)
    )
    got = page_columns.all_pieces(image)
    assert len(got) == 3 and sum(p.width for p in got) == WIDTH


def test_a_header_comes_before_every_column() -> None:
    columns = [(60, 320, 300, 1300), (380, 320, 620, 1300)]
    columns.append((700, 320, 940, 1300))
    got = page_columns.all_pieces(page(HEADER, *columns))
    assert len(got) == 4 and got[0].width == WIDTH
    assert got[0].height < got[1].height


def test_a_page_of_one_column_is_one_piece() -> None:
    image = page((80, 80, 920, 1300))
    assert page_columns.all_pieces(image) == [image]


def test_the_narrow_side_is_found_apart() -> None:
    image = page(DATES, JOBS)
    got = page_columns.narrow_side(image)
    assert got is not None and got.width < WIDTH / 2


@pytest.mark.parametrize("blocks", [(LEFT, RIGHT), ((80, 80, 920, 1300),)])
def test_other_pages_have_no_narrow_side(blocks) -> None:
    assert page_columns.narrow_side(page(*blocks)) is None


FOOTER = (80, 1340, 920, 1359)


def test_a_footer_across_the_page_is_cut_off() -> None:
    got = page_columns.find(page(LEFT, RIGHT, FOOTER))
    assert got and 460 <= got.cut <= 540 and got.footer >= 1300
    pieces = page_columns.pieces(page(LEFT, RIGHT, FOOTER), got)
    assert [p.height for p in pieces][-1] == HEIGHT - got.footer


def test_a_footer_is_read_after_the_columns() -> None:
    image = page(LEFT, RIGHT, FOOTER)
    got = page_columns.find(image)
    assert got
    pieces = page_columns.pieces(image, got)
    assert len(pieces) == 3
    assert pieces[0].width < WIDTH and pieces[-1].width == WIDTH


def test_a_footer_over_one_column_makes_no_column() -> None:
    one = (80, 80, 920, 1300)
    assert page_columns.find(page(one, FOOTER)) is None


def test_last_lines_of_two_columns_are_no_footer() -> None:
    left = [(80, 80, 460, 1100), (80, 1250, 460, 1300)]
    right = [(540, 80, 920, 1100), (540, 1250, 920, 1300)]
    got = page_columns.find(page(*left, *right))
    assert got and got.footer == 0
