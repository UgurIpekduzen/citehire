import io

import pytest
from PIL import Image, ImageDraw

import config
from src.knowledge import ocr


def page_image(text: str = "Data engineer, 5 years") -> Image.Image:
    image = Image.new("RGB", (400, 200), "white")
    ImageDraw.Draw(image).text((20, 80), text, fill="black")
    return image


def encode(image: Image.Image, fmt: str) -> bytes:
    buffer = io.BytesIO()
    image.save(buffer, format=fmt)
    return buffer.getvalue()


def pdf_of(pages: int) -> bytes:
    images = [page_image(f"page {n}") for n in range(pages)]
    buffer = io.BytesIO()
    images[0].save(
        buffer, format="PDF", save_all=True, append_images=images[1:]
    )
    return buffer.getvalue()


class Reader:
    """A stand-in for the OCR model that answers the given texts in turn."""

    def __init__(self, *texts: str) -> None:
        self.texts = list(texts)
        self.pages: list[bytes] = []

    def __call__(self, png: bytes) -> str:
        self.pages.append(png)
        return self.texts[min(len(self.pages), len(self.texts)) - 1]


def test_a_pdf_page_becomes_a_png_for_the_model() -> None:
    reader = Reader("Data engineer")
    result = ocr.read_cv(pdf_of(1), reader)
    assert result.text == "Data engineer" and result.pages == 1
    assert reader.pages[0].startswith(ocr.PNG_SIGNATURE)
    with Image.open(io.BytesIO(reader.pages[0])) as drawn:
        assert drawn.width > 0 and drawn.height > 0


def test_the_pages_of_a_pdf_are_read_in_order_and_joined() -> None:
    reader = Reader("first", "second", "third")
    result = ocr.read_cv(pdf_of(3), reader)
    assert result.text == "first\n\nsecond\n\nthird"
    # The three pages, and the top of the first once more.
    assert result.pages == 3 and len(reader.pages) == 4


@pytest.mark.parametrize("fmt", ["PNG", "JPEG"])
def test_an_image_is_one_page(fmt: str) -> None:
    reader = Reader("from an image")
    result = ocr.read_cv(encode(page_image(), fmt), reader)
    assert result.text == "from an image" and result.pages == 1


def test_a_blank_page_is_skipped_in_the_text() -> None:
    result = ocr.read_cv(pdf_of(2), Reader("  ", "second"))
    assert result.text == "second" and result.pages == 2


def test_a_file_without_any_text_is_an_error() -> None:
    with pytest.raises(ocr.OcrError, match="no text"):
        ocr.read_cv(pdf_of(1), Reader(" \n"))


@pytest.mark.parametrize(
    ("data", "reason"),
    [
        (b"", "empty"),
        (b"just some text, not a CV file", "not a PDF, PNG or JPEG"),
        (b"%PDF-1.7 broken", "broken or needs a password"),
        (ocr.PNG_SIGNATURE + b"truncated", "cannot be decoded"),
        (ocr.JPEG_SIGNATURE + b"truncated", "cannot be decoded"),
    ],
)
def test_a_bad_file_gives_a_clear_error_and_no_model_call(
    data: bytes, reason: str
) -> None:
    reader = Reader("never used")
    with pytest.raises(ocr.CvFileError, match=reason):
        ocr.read_cv(data, reader)
    assert reader.pages == []


def test_a_pdf_with_too_many_pages_is_refused() -> None:
    with pytest.raises(ocr.CvFileError, match="pages"):
        ocr.read_cv(pdf_of(config.OCR_MAX_PAGES + 1), Reader("x"))


def test_a_file_over_the_size_limit_is_refused() -> None:
    big = ocr.PDF_SIGNATURE + b"0" * config.OCR_MAX_FILE_BYTES
    with pytest.raises(ocr.CvFileError, match="bigger"):
        ocr.read_cv(big, Reader("x"))


def test_the_type_comes_from_the_bytes_not_from_a_name() -> None:
    # A PNG is read as a PNG whatever the caller calls it.
    result = ocr.read_cv(encode(page_image(), "PNG"), Reader("ok"))
    assert result.text == "ok"


def test_an_error_message_does_not_carry_the_cv_text() -> None:
    secret = "Jane Doe jane@example.com"
    with pytest.raises(ocr.CvFileError) as caught:
        ocr.read_cv(secret.encode(), Reader("x"))
    assert secret not in str(caught.value)


def failing_reader(png: bytes) -> str:
    raise ocr.OcrError("down")


class Unloader:
    def __init__(self) -> None:
        self.calls = 0

    def __call__(self) -> None:
        self.calls += 1


def test_a_batch_reads_every_file_and_unloads_once() -> None:
    unload = Unloader()
    outcomes = ocr.read_many(
        [pdf_of(1), b"junk", pdf_of(1)], Reader("a", "b"), unload
    )
    assert [o.result.text if o.result else None for o in outcomes] == [
        "a",
        None,
        "b",
    ]
    assert isinstance(outcomes[1].error, ocr.CvFileError)
    assert unload.calls == 1


def test_a_failing_model_is_reported_per_file_and_still_unloads() -> None:
    unload = Unloader()
    outcomes = ocr.read_many([pdf_of(1), pdf_of(1)], failing_reader, unload)
    assert all(isinstance(o.error, ocr.OcrError) for o in outcomes)
    assert unload.calls == 1


def test_an_empty_batch_does_not_unload() -> None:
    unload = Unloader()
    assert ocr.read_many([], Reader("x"), unload) == []
    assert unload.calls == 0


LONG_LINE = "Backend developer with eight years of experience in Go and SQL"


def text_pdf(*page_texts: str | None) -> bytes:
    """Build a small PDF by hand; a page of None has no text at all."""
    objects = [b"<< /Type /Catalog /Pages 2 0 R >>"]
    count = len(page_texts)
    kids = " ".join(f"{3 + 2 * i} 0 R" for i in range(count))
    objects.append(
        f"<< /Type /Pages /Kids [{kids}] /Count {count} >>".encode()
    )
    font = 3 + 2 * count
    for i, text in enumerate(page_texts):
        content = b""
        if text is not None:
            content = f"BT /F1 12 Tf 50 700 Td ({text}) Tj ET".encode()
        objects.append(
            f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
            f"/Contents {4 + 2 * i} 0 R "
            f"/Resources << /Font << /F1 {font} 0 R >> >> >>".encode()
        )
        objects.append(
            b"<< /Length %d >>\nstream\n" % len(content)
            + content
            + b"\nendstream"
        )
    objects.append(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>")
    out = b"%PDF-1.4\n"
    offsets = []
    for number, body in enumerate(objects, start=1):
        offsets.append(len(out))
        out += b"%d 0 obj\n" % number + body + b"\nendobj\n"
    xref = len(out)
    out += b"xref\n0 %d\n0000000000 65535 f \n" % (len(objects) + 1)
    for offset in offsets:
        out += b"%010d 00000 n \n" % offset
    out += b"trailer\n<< /Size %d /Root 1 0 R >>\n" % (len(objects) + 1)
    return out + b"startxref\n%d\n%%%%EOF\n" % xref


def test_the_text_layer_of_a_pdf_is_never_read() -> None:
    reader = Reader("what the model saw")
    result = ocr.read_cv(text_pdf(LONG_LINE), reader)
    assert result.text == "what the model saw"
    assert LONG_LINE not in result.text
    assert result.pages == 1 and len(reader.pages) == 2


def test_every_page_goes_to_the_model() -> None:
    reader = Reader("page text")
    result = ocr.read_cv(text_pdf(LONG_LINE, None), reader)
    assert result.pages == 2 and len(reader.pages) == 3
    assert result.text == "page text\n\npage text"


def test_a_batch_loads_and_unloads_the_model_once() -> None:
    unload = Unloader()
    outcomes = ocr.read_many([text_pdf(LONG_LINE)] * 2, Reader("x"), unload)
    assert all(o.result for o in outcomes)
    assert unload.calls == 1


@pytest.mark.parametrize("fmt", ["PDF", "PNG", "JPEG"])
def test_every_page_goes_with_a_white_border(fmt: str) -> None:
    """Text near the top edge was skipped by the model: pages are framed.

    The border is a share of the width, white, on every side, for a drawn
    PDF page and for an image alike.
    """
    black = Image.new("RGB", (400, 600), "black")
    reader = Reader("text")
    ocr.read_cv(encode(black, fmt), reader)
    with Image.open(io.BytesIO(reader.pages[0])) as sent:
        sent = sent.convert("RGB")
        width, height = sent.size
        # What the model gets minus the border is the page as drawn.
        inner = round(width / (1 + 2 * ocr.PAGE_BORDER))
        border = (width - inner) // 2
        assert border >= round(inner * ocr.PAGE_BORDER) - 1 > 0
        assert height > width
        for spot in ((2, 2), (width // 2, border // 2), (border // 2, 300)):
            assert sent.getpixel(spot) == (255, 255, 255)
        assert sent.getpixel((width // 2, height // 2)) == (0, 0, 0)
