"""Read a CV file (PDF or image) into text, with OCR only where needed.

The file arrives as bytes. This module checks it and reads each page the
cheapest way that works:

- a PDF page that carries a text layer (a digital PDF) gives its text
  directly: no model, no GPU, milliseconds;
- a page without one (a scan, a photo, a PNG or JPEG) is drawn as an
  image and read by the OCR model on the local Ollama server.

The text of the pages is joined and then goes to identity separation
(src/identity/intake.py) like any other CV text.

Checks that give a clear error instead of a crash or an empty result:

- the file type is decided from its first bytes, not its name: a PDF, a
  PNG or a JPEG; anything else is refused;
- a file over OCR_MAX_FILE_BYTES, a PDF over OCR_MAX_PAGES pages, a
  password-protected or broken PDF and an image that cannot be decoded
  are refused with a message that names the reason;
- a model that finds no text on any page is an error, not an empty CV.

The CV text is personal data: it is sent to the local server only, never
logged here and never put into an error message.

Memory: the OCR model and qwen3:8b do not fit the machine together
(see config.OCR_MODEL), so Ollama swaps them and a swap costs about 15 s
(measured). `read_many` therefore reads a whole batch of
files with the OCR model loaded once and then unloads it, so the caller
pays the swap once per batch and not once per CV.

What is not done here: structuring the text (cv_structure.py) or
judging it. Nothing here knows identity.
"""

import base64
import io
import json
import time
import urllib.request
from collections.abc import Callable
from dataclasses import dataclass

import pypdfium2
from PIL import Image, UnidentifiedImageError

import config

# A PDF page with fewer letters than this in its text layer is treated as
# a scan: a scanned page often has no layer, or a few stray characters.
# A page of real CV text has hundreds.
MIN_TEXT_LAYER_CHARS = 40
# Pages are drawn at this scale (1.0 is 72 dpi). Chosen by
# trial; see the comment at the call in `render_pdf`.
PAGE_SCALE = 2.0
PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"
JPEG_SIGNATURE = b"\xff\xd8\xff"
PDF_SIGNATURE = b"%PDF-"
REQUEST_TIMEOUT_SECONDS = 300
# What the OCR model is asked; plain text, no layout markup.
OCR_PROMPT = "Free OCR."


class CvFileError(Exception):
    """The file is not a CV file this pipeline can read."""


class OcrError(Exception):
    """The OCR model could not give a usable text."""


class NoTextError(OcrError):
    """The file was read and holds no text (a blank page, a photo).

    A fault of the file, not of the model server: the API answers it with a
    422 and not a 503.
    """


@dataclass(frozen=True)
class OcrResult:
    """The text of a CV file and what reading it cost."""

    text: str
    pages: int
    seconds: float
    # How many of the pages needed the OCR model; the rest had text.
    ocr_pages: int = 0


# A page reader: PNG bytes of one page -> its text.
PageReader = Callable[[bytes], str]


def to_png(image: Image.Image) -> bytes:
    """Encode an image as PNG bytes."""
    buffer = io.BytesIO()
    image.convert("RGB").save(buffer, format="PNG")
    return buffer.getvalue()


@dataclass(frozen=True)
class Page:
    """One page: its text from the PDF layer, or an image for the model."""

    text: str | None = None
    png: bytes | None = None


def letters(text: str) -> int:
    """Count the non-space characters of a text."""
    return sum(not c.isspace() for c in text)


def read_pdf(data: bytes) -> list[Page]:
    """Read every page of a PDF: its text layer, or a drawn image.

    Raises:
        CvFileError: If the PDF is broken, protected by a password, has
            no pages or has more than OCR_MAX_PAGES.
    """
    try:
        document = pypdfium2.PdfDocument(data)
    except pypdfium2.PdfiumError as error:
        raise CvFileError(
            "the PDF cannot be opened: it is broken or needs a password"
        ) from error
    try:
        count = len(document)
        if count == 0:
            raise CvFileError("the PDF has no pages")
        if count > config.OCR_MAX_PAGES:
            raise CvFileError(
                f"the PDF has {count} pages; at most "
                f"{config.OCR_MAX_PAGES} are read"
            )
        return [read_pdf_page(document[i]) for i in range(count)]
    finally:
        document.close()


def read_pdf_page(page: pypdfium2.PdfPage) -> Page:
    """Take the text layer of a page when it has one, else draw the page."""
    textpage = page.get_textpage()
    try:
        text = textpage.get_text_range()
    finally:
        textpage.close()
    if letters(text) >= MIN_TEXT_LAYER_CHARS:
        return Page(text=text)
    return Page(png=to_png(page.render(scale=PAGE_SCALE).to_pil()))


def load_image(data: bytes) -> list[Page]:
    """Decode a PNG or JPEG and return it as the one page of a CV.

    Raises:
        CvFileError: If the image cannot be decoded or is too large to
            decode safely.
    """
    try:
        with Image.open(io.BytesIO(data)) as image:
            image.load()
            return [Page(png=to_png(image))]
    except (
        UnidentifiedImageError,
        Image.DecompressionBombError,
        OSError,
    ) as error:
        raise CvFileError("the image cannot be decoded") from error


def load_pages(data: bytes) -> list[Page]:
    """Check a CV file and return its pages.

    Raises:
        CvFileError: If the file is empty, too big, of an unsupported
            type or cannot be decoded.
    """
    if not data:
        raise CvFileError("the file is empty")
    if len(data) > config.OCR_MAX_FILE_BYTES:
        raise CvFileError(
            f"the file is bigger than {config.OCR_MAX_FILE_BYTES} bytes"
        )
    if data.startswith(PDF_SIGNATURE):
        return read_pdf(data)
    if data.startswith((PNG_SIGNATURE, JPEG_SIGNATURE)):
        return load_image(data)
    raise CvFileError("the file is not a PDF, PNG or JPEG")


def recognise_page(png: bytes) -> str:
    """Send one page image to the OCR model and return its text.

    Raises:
        OcrError: If the server cannot be reached or answers badly.
    """
    body = {
        "model": config.OCR_MODEL,
        "messages": [
            {
                "role": "user",
                "content": OCR_PROMPT,
                "images": [base64.b64encode(png).decode("ascii")],
            }
        ],
        "stream": False,
        "options": {"temperature": 0},
    }
    request = urllib.request.Request(
        config.OLLAMA_URL + "/api/chat",
        data=json.dumps(body).encode("utf-8"),
        method="POST",
        headers={"Content-Type": "application/json"},
    )
    try:
        with urllib.request.urlopen(
            request, timeout=REQUEST_TIMEOUT_SECONDS
        ) as response:
            answer = json.loads(response.read())
        return answer["message"]["content"]
    except (OSError, KeyError, ValueError) as error:
        raise OcrError(
            f"the OCR model did not give a usable answer: "
            f"{type(error).__name__}"
        ) from error


def unload_model() -> None:
    """Ask Ollama to drop the OCR model from memory now.

    Raises:
        OcrError: If the server cannot be reached.
    """
    request = urllib.request.Request(
        config.OLLAMA_URL + "/api/generate",
        data=json.dumps({"model": config.OCR_MODEL, "keep_alive": 0}).encode(
            "utf-8"
        ),
        method="POST",
        headers={"Content-Type": "application/json"},
    )
    try:
        with urllib.request.urlopen(
            request, timeout=REQUEST_TIMEOUT_SECONDS
        ) as response:
            response.read()
    except OSError as error:
        raise OcrError(
            f"the OCR model could not be unloaded: {type(error).__name__}"
        ) from error


@dataclass(frozen=True)
class Outcome:
    """The result for one file of a batch: its text or the reason why not."""

    result: OcrResult | None = None
    error: CvFileError | OcrError | None = None


class CountingReader:
    """Wrap a page reader and count the pages it was asked to read."""

    def __init__(self, read_page: PageReader) -> None:
        """Remember the reader to wrap."""
        self.read_page = read_page
        self.calls = 0

    def __call__(self, png: bytes) -> str:
        """Read one page image with the wrapped reader."""
        self.calls += 1
        return self.read_page(png)


def read_many(
    files: list[bytes],
    read_page: PageReader = recognise_page,
    unload: Callable[[], None] = unload_model,
) -> list[Outcome]:
    """Read a batch of CV files with the OCR model loaded once.

    A file that cannot be read gives an `Outcome` with its error; the
    other files are still read. When the batch is done the OCR model is
    unloaded so that the language model can load without a second model
    in memory. If no page needed the model, nothing is unloaded and the
    model server is not contacted.

    Args:
        files: The bytes of each CV file.
        read_page: The function that reads one page image.
        unload: The function that unloads the OCR model; replaced in tests.
    """
    reader = CountingReader(read_page)
    outcomes: list[Outcome] = []
    try:
        for data in files:
            try:
                outcomes.append(Outcome(result=read_cv(data, reader)))
            except (CvFileError, OcrError) as error:
                outcomes.append(Outcome(error=error))
    finally:
        if reader.calls:
            unload()
    return outcomes


def read_cv(data: bytes, read_page: PageReader = recognise_page) -> OcrResult:
    """Turn a CV file into text.

    Args:
        data: The bytes of a PDF, PNG or JPEG file.
        read_page: The function that reads one page image; replaced in
            tests.

    Raises:
        CvFileError: If the file cannot be used (see `load_pages`).
        OcrError: If the model fails or finds no text.
    """
    pages = load_pages(data)
    started = time.perf_counter()
    texts = [
        page.text if page.png is None else read_page(page.png)
        for page in pages
    ]
    text = "\n\n".join(t.strip() for t in texts if t and t.strip())
    if not text:
        raise NoTextError("no text was found in the file")
    return OcrResult(
        text,
        len(pages),
        time.perf_counter() - started,
        sum(page.png is not None for page in pages),
    )
