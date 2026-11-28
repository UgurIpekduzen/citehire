"""A page the model does not answer for is read again in two halves.

Four dense two-column pages gave no answer within the time limit (measured
2026-11-28). Without the white border three were answered, but one was then
written with lines repeated; cut across into two halves all four were
answered.
"""

import io
import urllib.error

import pytest
from PIL import Image, ImageDraw

import config
from src.knowledge import ocr


def png(width: int = 500, height: int = 700) -> bytes:
    buffer = io.BytesIO()
    Image.new("RGB", (width, height), "black").save(buffer, format="PNG")
    return buffer.getvalue()


def height_of(data: bytes) -> int:
    with Image.open(io.BytesIO(data)) as image:
        return image.height


def lined(*bands: tuple[int, int], height: int = 700) -> bytes:
    """A framed white page with black bands at the given heights."""
    page = Image.new("RGB", (500, height), "white")
    draw = ImageDraw.Draw(page)
    for start, end in bands:
        draw.rectangle((50, start, 450, end - 1), fill="black")
    return ocr.to_png(page)


class Hanging:
    """Gives no answer for the whole page; answers smaller pieces in turn."""

    def __init__(self, *pieces: str | None) -> None:
        self.pieces = list(pieces)
        self.heights: list[int] = []

    def __call__(self, data: bytes) -> str:
        self.heights.append(height_of(data))
        answer = self.pieces.pop(0) if len(self.heights) > 1 else None
        if answer is None:
            raise ocr.OcrTimeoutError("no answer")
        return answer


UPPER = "Zerrin Kavakli warehouse\nBackend developer Istanbul\n"
LOWER = "Experience at Northwind\nBuilt reporting services\n"


def cut_at(data: bytes) -> int:
    """Where `ocr.halves` cuts a page, in the page without its border."""
    top, _ = ocr.halves(data)
    with Image.open(io.BytesIO(ocr.unframed(top))) as half:
        return half.height


def test_the_frame_comes_off_as_it_was_put_on() -> None:
    plain = Image.new("RGB", (500, 700), "black")
    with Image.open(io.BytesIO(ocr.unframed(ocr.to_png(plain)))) as got:
        assert got.size == plain.size and got.tobytes() == plain.tobytes()


def test_a_page_is_cut_between_lines() -> None:
    """The middle is inside a band: the cut goes to the gap near it."""
    assert 370 <= cut_at(lined((100, 300), (320, 370), (400, 600))) < 400


def test_the_cut_is_in_the_middle_of_a_gap() -> None:
    assert abs(cut_at(lined((100, 200), (500, 600))) - 350) <= 1


def test_a_page_with_no_gap_is_cut_in_the_middle() -> None:
    assert cut_at(lined((0, 700))) == 350


def test_the_halves_hold_the_whole_page() -> None:
    page = lined((100, 300), (400, 600))
    sizes = []
    for half in ocr.halves(page):
        with Image.open(io.BytesIO(ocr.unframed(half))) as image:
            sizes.append(image.height)
    assert sum(sizes) == 700


def test_a_page_with_no_answer_is_read_in_halves() -> None:
    reader = Hanging(UPPER, LOWER, UPPER)
    result = ocr.read_cv(png(), reader)
    assert result.text == (UPPER + LOWER).strip()
    assert reader.heights[1] < reader.heights[0] > reader.heights[2]


def test_such_a_page_marks_the_cv() -> None:
    """The second look agrees; the mark comes from the halves."""
    result = ocr.read_cv(png(), Hanging(UPPER, LOWER, UPPER))
    assert result.partly_read


def test_a_second_look_with_no_answer_only_marks() -> None:
    result = ocr.read_cv(png(), Hanging(UPPER, LOWER, None))
    assert result.partly_read and result.text == (UPPER + LOWER).strip()


@pytest.mark.parametrize("pieces", [(None,), (UPPER, None)])
def test_a_half_with_no_answer_is_an_error(pieces) -> None:
    reader = Hanging(*pieces)
    with pytest.raises(ocr.OcrTimeoutError):
        ocr.read_cv(png(), reader)
    assert len(reader.heights) == 1 + len(pieces)


class Down:
    """A server that fails every request."""

    def __init__(self) -> None:
        self.calls = 0

    def __call__(self, data: bytes) -> str:
        self.calls += 1
        raise ocr.OcrError("down")


class Failing:
    """Stands for urlopen: keeps the time limit and fails."""

    def __init__(self, error: Exception) -> None:
        self.error, self.timeout = error, None

    def __call__(self, request, timeout):
        self.timeout = timeout
        raise self.error


def test_another_failure_is_not_tried_again() -> None:
    """A server that is down is down for the unframed page too."""
    reader = Down()
    with pytest.raises(ocr.OcrError):
        ocr.read_cv(png(), reader)
    assert reader.calls == 1


@pytest.mark.parametrize(
    "error", [TimeoutError(), urllib.error.URLError(TimeoutError())]
)
def test_a_time_limit_is_told_apart(monkeypatch, error) -> None:
    late = Failing(error)
    monkeypatch.setattr(ocr.urllib.request, "urlopen", late)
    with pytest.raises(ocr.OcrTimeoutError):
        ocr.recognise_page(png())
    assert late.timeout == config.OCR_PAGE_SECONDS


def test_a_refused_connection_is_no_time_limit(monkeypatch) -> None:
    refused = Failing(urllib.error.URLError(ConnectionRefusedError()))
    monkeypatch.setattr(ocr.urllib.request, "urlopen", refused)
    with pytest.raises(ocr.OcrError) as caught:
        ocr.recognise_page(png())
    assert not isinstance(caught.value, ocr.OcrTimeoutError)
