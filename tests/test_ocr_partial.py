"""A page the model read in part is marked, by a second look at its top.

The model left the top of some pages unread without any error (measured
2026-11-28). The first page's top is read again by itself; lines it holds
that the page's text does not mean the page was read in part.
"""

import io

from PIL import Image

from src.knowledge import ocr

TOP = "Zerrin Kavakli warehouse\nBackend developer Istanbul\nContact details\n"
BODY = "Experience at Northwind\nBuilt reporting services\n"


def png(height: int = 400) -> bytes:
    buffer = io.BytesIO()
    Image.new("RGB", (300, height), "white").save(buffer, format="PNG")
    return buffer.getvalue()


def height_of(data: bytes) -> int:
    with Image.open(io.BytesIO(data)) as image:
        return image.height


class Reader:
    """Answers a whole page one way and a top part another."""

    def __init__(self, whole: str, top: str) -> None:
        self.whole, self.top = whole, top
        self.heights: list[int] = []

    def __call__(self, data: bytes) -> str:
        self.heights.append(height_of(data))
        return self.top if self.heights[-1] < self.heights[0] else self.whole


def test_a_page_read_whole_is_not_marked() -> None:
    reader = Reader(TOP + BODY, TOP + "cut li")
    result = ocr.read_cv(png(), reader)
    assert not result.partly_read and result.text == (TOP + BODY).strip()
    assert len(reader.heights) == 2 and reader.heights[1] < reader.heights[0]


def test_a_top_the_page_lacks_marks_it() -> None:
    result = ocr.read_cv(png(), Reader(BODY, TOP + "cut li"))
    assert result.partly_read
    assert result.text == BODY.strip()


def test_one_missing_line_is_no_mark() -> None:
    """A single line differs too often between two readings to say."""
    whole = TOP.split("\n", 1)[1] + BODY
    result = ocr.read_cv(png(), Reader(whole, TOP + "cut li"))
    assert not result.partly_read


def test_the_top_keeps_the_white_border() -> None:
    page = ocr.to_png(Image.new("RGB", (500, 700), "black"))
    with Image.open(io.BytesIO(ocr.top_of_page(page))) as top:
        assert top.getpixel((0, 0)) == (255, 255, 255)
        assert top.getpixel((top.width // 2, top.height - 1)) == (255,) * 3
        assert top.getpixel((top.width // 2, top.height // 2)) == (0, 0, 0)


def test_the_top_matches_what_was_measured() -> None:
    """Cropping the framed page gives the framed top of the plain page."""
    plain = Image.new("RGB", (500, 700), "white")
    plain.paste((0, 0, 0), (40, 30, 200, 60))
    measured = ocr.to_png(plain.crop((0, 0, 500, round(700 * 0.4))))
    with (
        Image.open(io.BytesIO(measured)) as a,
        Image.open(io.BytesIO(ocr.top_of_page(ocr.to_png(plain)))) as b,
    ):
        assert a.size == b.size and a.tobytes() == b.tobytes()


def test_only_the_first_page_is_looked_at_twice() -> None:
    buffer = io.BytesIO()
    pages = [Image.new("RGB", (300, 400), "white") for _ in range(3)]
    pages[0].save(buffer, format="PDF", save_all=True, append_images=pages[1:])
    reader = Reader(TOP + BODY, TOP)
    result = ocr.read_cv(buffer.getvalue(), reader)
    assert result.pages == 3 and len(reader.heights) == 4
