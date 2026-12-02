"""Read a CV file (PDF or image) into text with the OCR model, always.

The file arrives as bytes. This module checks it, draws every page as an
image (a PDF page is rendered, a PNG or JPEG is one page) and reads each
image with the OCR model on the local Ollama server. A PDF's own text
layer is never read: the text of a CV comes from one source only, what
the OCR model sees on the page, so a digital PDF, a scan and a photo are
read the same way and a hidden layer (text that is not visible on the
page) never reaches the pipeline.

The text of the pages is joined and then goes to identity separation
(src/identity/intake.py) like any other CV text.

The model sometimes leaves the top of a page unread without an error, so the
top of every page is read a second time by itself; lines found there and not
in the page's text mark the CV as read in part, and a lost beginning of the
page is put back. A page therefore costs two reads.

Dates that stand apart from their line, at the right edge or in a column at
the left, were written after all the jobs or left out. On such a page a copy
with those rows joined (`page_rows.py`) is read once more as a guide, and
only the ranges of dates are moved to the job's line in the text of the
page as drawn, or added there when it lost them (`date_places.py`). The
joined copy itself is never the text: read in place of the page, an
untouched header was read otherwise and identity values were lost
(2026-12-01).

A page of columns is read one column at a time, a header across the page
first (`page_columns.py`): read whole, the model wrote parts of such pages
twice, dropped others and sometimes gave no answer. A page that would come
apart in more than `config.OCR_MAX_PIECES` is read whole. A page with a
narrow side column is read whole and that column once more, added when the
page's text lacks it. On such pages the model also went past whole jobs
with no error and nothing at the top to show it, so the page is read once
more in two halves; when those hold `config.OCR_HALVES_GAIN` words or more
beyond the first reading, their text is taken and the CV is marked.

Some pages get no answer at all. A page with no answer within
`config.OCR_PAGE_SECONDS` is cut across, between two lines near its middle,
the halves are read one after the other, and the CV is marked: two columns
come out as the upper part of both and then the lower part of both.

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
judging it. Nothing here knows identity. A part left out below the top of a
page with no side column, or a single line lost there, is not seen. A page
with a half that gets no answer fails the whole file.
"""

import base64
import io
import json
import re
import time
import unicodedata
import urllib.request
from collections import Counter
from collections.abc import Callable
from dataclasses import dataclass

import pypdfium2
from PIL import Image, ImageOps, UnidentifiedImageError

import config
from src.knowledge import date_places, page_columns, page_rows

# Pages are drawn at this scale (1.0 is 72 dpi). Chosen by
# trial; see the comment at the call in `render_pdf`.
PAGE_SCALE = 2.0
# A white border put around every page, as a share of its width, before the
# model sees it. The model skipped text near the top edge of a sparse page:
# the name line was read on 21 of 34 made-up pages as drawn and on 34 of 34
# with this border (trial of 2026-11-27); a word in the prompt did not help.
PAGE_BORDER = 0.08
# A pixel darker than this is ink when a place to cut a page is looked for.
INK_LEVEL = 128
# How far from the middle, as a share of the height, a page may be cut to
# pass between two lines; with no gap so near, it is cut at the middle.
CUT_REACH = 0.25
# Rows kept between a cut and the ink next to it, where the gap allows.
CUT_MARGIN = 4
PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"
JPEG_SIGNATURE = b"\xff\xd8\xff"
PDF_SIGNATURE = b"%PDF-"
# For the call that unloads the model; a page has its own limit in config.
REQUEST_TIMEOUT_SECONDS = 300
# What the OCR model is asked; plain text, no layout markup.
OCR_PROMPT = "Free OCR."


class CvFileError(Exception):
    """The file is not a CV file this pipeline can read."""


class OcrError(Exception):
    """The OCR model could not give a usable text."""


class OcrTimeoutError(OcrError):
    """The model gave no answer for a page within the time limit."""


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
    # True when a second look at a page's top held what its text lacks, or a
    # page gave an answer only in halves.
    partly_read: bool = False
    # True when a page still holds a range of dates apart from any job after
    # the guide (`date_places.left_apart`): a job's years may be unknown.
    dates_apart: bool = False


# A page reader: PNG bytes of one page -> its text.
PageReader = Callable[[bytes], str]


def to_png(image: Image.Image) -> bytes:
    """Frame a page with a white border and encode it as PNG bytes."""
    page = image.convert("RGB")
    framed = ImageOps.expand(
        page, border=round(page.width * PAGE_BORDER), fill="white"
    )
    buffer = io.BytesIO()
    framed.save(buffer, format="PNG")
    return buffer.getvalue()


def read_pdf(data: bytes) -> list[bytes]:
    """Draw every page of a PDF as a PNG image.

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
        return [draw_page(document[i]) for i in range(count)]
    finally:
        document.close()


def draw_page(page: pypdfium2.PdfPage) -> bytes:
    """Draw a PDF page as a PNG; its text layer is not read."""
    return to_png(page.render(scale=PAGE_SCALE).to_pil())


def load_image(data: bytes) -> list[bytes]:
    """Decode a PNG or JPEG and return it as the one page of a CV.

    Raises:
        CvFileError: If the image cannot be decoded or is too large to
            decode safely.
    """
    try:
        with Image.open(io.BytesIO(data)) as image:
            image.load()
            return [to_png(image)]
    except (
        UnidentifiedImageError,
        Image.DecompressionBombError,
        OSError,
    ) as error:
        raise CvFileError("the image cannot be decoded") from error


def load_pages(data: bytes) -> list[bytes]:
    """Check a CV file and return its pages as PNG images.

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


# Markdown the model puts around headings, most of all when it is shown one
# column (8 of 28 two column pages on 2026-11-29, none read whole): a `#`
# opening a line, a line that is bold as a whole, a bold label with a colon.
HASH_HEADING = re.compile(r"^([ \t]*)#{1,6}[ \t]+(?=\S)", re.MULTILINE)
BOLD_LINE = re.compile(
    r"^([ \t]*)\*\*((?:(?!\*\*).)+)\*\*([ \t]*:?[ \t]*)$", re.MULTILINE
)
BOLD_LABEL = re.compile(
    r"^([ \t]*)\*\*([^*\n]{1,40}?)(?:(:)\*\*|\*\*(?=[ \t]*:))", re.MULTILINE
)


def plain_headings(text: str) -> str:
    """A page's text with the markdown marks of its headings taken off.

    Readers of headings expect the words alone: `**Address**` was not seen
    as an address heading, `**Skills**: ...` not as a list of skills. Marks
    inside a line are left, as the page may really hold them.
    """
    text = HASH_HEADING.sub(r"\1", text)
    text = BOLD_LINE.sub(r"\1\2\3", text)
    return BOLD_LABEL.sub(r"\1\2\3", text)


def recognise_page(png: bytes) -> str:
    """Send one page image to the OCR model and return its text.

    The markdown marks of headings are taken off (`plain_headings`).

    Raises:
        OcrTimeoutError: If no answer came within the time limit for a page.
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
            request, timeout=config.OCR_PAGE_SECONDS
        ) as response:
            answer = json.loads(response.read())
        return plain_headings(answer["message"]["content"])
    except (OSError, KeyError, TypeError, ValueError) as error:
        # urllib hands a late connection over wrapped, a late answer bare.
        late = isinstance(getattr(error, "reason", error), TimeoutError)
        kind = OcrTimeoutError if late else OcrError
        raise kind(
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
    in memory. If no page was read (every file was refused before the
    model), nothing is unloaded and the model server is not contacted.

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


def top_of_page(png: bytes) -> bytes:
    """The top part of a framed page, with the same white border round it."""
    with Image.open(io.BytesIO(png)) as framed:
        border = round(framed.width * PAGE_BORDER / (1 + 2 * PAGE_BORDER))
        height = round((framed.height - 2 * border) * config.OCR_TOP_SHARE)
        top = framed.crop((0, 0, framed.width, border + height))
        whole = Image.new("RGB", (top.width, top.height + border), "white")
        whole.paste(top, (0, 0))
    buffer = io.BytesIO()
    whole.save(buffer, format="PNG")
    return buffer.getvalue()


def without_border(framed: Image.Image) -> Image.Image:
    """The page inside a framed image."""
    border = round(framed.width * PAGE_BORDER / (1 + 2 * PAGE_BORDER))
    return framed.crop(
        (border, border, framed.width - border, framed.height - border)
    )


def unframed(png: bytes) -> bytes:
    """A framed page without its white border."""
    with Image.open(io.BytesIO(png)) as framed:
        page = without_border(framed)
    buffer = io.BytesIO()
    page.save(buffer, format="PNG")
    return buffer.getvalue()


def blank_runs(page: Image.Image) -> list[tuple[int, int]]:
    """The runs of rows with no ink, as (first row, row after the last)."""
    grey = page.convert("L")
    runs: list[tuple[int, int]] = []
    start = None
    for row in range(grey.height + 1):
        blank = row < grey.height and (
            grey.crop((0, row, grey.width, row + 1)).getextrema()[0]
            >= INK_LEVEL
        )
        if blank and start is None:
            start = row
        elif not blank and start is not None:
            runs.append((start, row))
            start = None
    return runs


def cut_row(page: Image.Image) -> int:
    """The row to cut a page at: in the gap nearest its middle."""
    middle = page.height // 2
    near = []
    for start, end in blank_runs(page):
        margin = min((end - start) // 2, CUT_MARGIN)
        row = min(max(middle, start + margin), end - margin)
        if abs(row - middle) <= page.height * CUT_REACH:
            near.append(row)
    return min(near, key=lambda row: abs(row - middle), default=middle)


def halves(png: bytes) -> list[bytes]:
    """A framed page as two framed halves, the upper one first."""
    with Image.open(io.BytesIO(unframed(png))) as page:
        row = cut_row(page)
        return [
            to_png(page.crop((0, 0, page.width, row))),
            to_png(page.crop((0, row, page.width, page.height))),
        ]


def read_whole_or_halved(
    read_page: PageReader, png: bytes
) -> tuple[str, bool]:
    """Read a page, in two halves when it gets no answer whole.

    Reading it without its border was tried first (2026-11-28): one page of
    four stayed unanswered and one was written with its lines repeated.

    Returns:
        The text, and whether the page had to be cut.

    Raises:
        OcrError: If the model fails, also when a half gets no answer in
            time.
    """
    try:
        return read_page(png), False
    except OcrTimeoutError:
        parts = [read_page(half).strip() for half in halves(png)]
        return "\n".join(part for part in parts if part), True


def column_pieces(png: bytes) -> list[bytes]:
    """The pieces a framed page is read in: itself, or header and columns.

    Itself too when there would be more than `config.OCR_MAX_PIECES`.
    """
    with Image.open(io.BytesIO(png)) as framed:
        parts = page_columns.all_pieces(without_border(framed))
        if not 1 < len(parts) <= config.OCR_MAX_PIECES:
            return [png]
        return [to_png(part) for part in parts]


def narrow_column(png: bytes) -> bytes | None:
    """The narrow column of a framed page, framed by itself, if any."""
    with Image.open(io.BytesIO(png)) as framed:
        side = page_columns.narrow_side(without_border(framed))
        return None if side is None else to_png(side)


def with_the_column(text: str, column: str) -> tuple[str, str]:
    """Add a page's side column when the page's text lacks it.

    Read whole, a page can leave a sidebar out altogether; read by columns,
    a column of dates would stand away from its rows. So the page is read
    whole and the column by itself, and it is added at the end only when at
    least half of its lines are not in the page's text.

    Returns:
        The text, and what was added at its end (empty when nothing was).
    """
    lines = [line for line in column.splitlines() if line_words(line)]
    if not lines or len(lines_missing(lines, text)) * 2 < len(lines):
        return text, ""
    added = column.strip()
    return f"{text.rstrip()}\n{added}", added


def words_beyond(second: str, first: str) -> int:
    """Words a second reading holds more often than the first."""
    counts = [
        Counter(re.findall(r"\w+", plain_word(text)))
        for text in (second, first)
    ]
    return (counts[0] - counts[1]).total()


def read_beside_column(
    read_page: PageReader, png: bytes, side: bytes, text: str
) -> tuple[str, bool, str]:
    """Check a page with a side column against two more readings.

    The column is read by itself and added when the page lacks it. Then the
    page is read in halves: the model went past whole jobs on such pages.
    Halves that hold clearly more than the page's reading and its column
    replace it, the column added again when they lack it.

    Args:
        read_page: The function that reads one page image.
        png: The framed page.
        side: Its narrow column, framed by itself.
        text: What reading the page whole gave.

    Returns:
        The text, whether it must be marked (a piece had to be cut, the
        halves replaced the first reading or got no answer in time), and
        what was added at its end.
    """
    column, halved = read_whole_or_halved(read_page, side)
    whole, added = with_the_column(text, column)
    try:
        parts = [read_page(half).strip() for half in halves(png)]
    except OcrTimeoutError:
        # The page is read by now: a late check must not lose the file.
        return whole, True, added
    again = "\n".join(part for part in parts if part)
    if words_beyond(again, whole) < config.OCR_HALVES_GAIN:
        return whole, halved, added
    text, added = with_the_column(again, column)
    return text, True, added


def read_page_image(
    read_page: PageReader, png: bytes
) -> tuple[str, bool, str]:
    """Read one page of a file, column by column when it has two.

    Returns:
        The text, whether the page must be marked as read in part, and the
        narrow column added at its end (empty when none was).

    Raises:
        OcrError: If the model fails or a half of a piece gets no answer.
    """
    parts = column_pieces(png)
    read = [read_whole_or_halved(read_page, p) for p in parts]
    text = "\n".join(part.strip() for part, _ in read if part.strip())
    halved = any(cut for _, cut in read)
    side = narrow_column(png) if len(parts) == 1 else None
    if side is None:
        return text, halved, ""
    text, marked, added = read_beside_column(read_page, png, side, text)
    return text, halved or marked, added


def joined_copy(png: bytes) -> bytes | None:
    """A copy of a framed page with its parted rows joined; None if none.

    A page of columns has none: joined whole, one column was written into
    the other (2026-12-01).
    """
    if len(column_pieces(png)) > 1:
        return None
    with Image.open(io.BytesIO(png)) as framed:
        page = page_rows.joined(without_border(framed))
    return None if page is None else to_png(page)


def dates_placed(
    read_page: PageReader, png: bytes, text: str
) -> tuple[str, int]:
    """Put the dates of a page's text beside their jobs, where it can.

    Returns:
        The text, and how many ranges were moved or added (0 when the page
        has no parted rows or the guide got no answer).
    """
    copy = joined_copy(png)
    if copy is None:
        return text, 0
    try:
        guide, _ = read_whole_or_halved(read_page, copy)
    except OcrError:
        # The page is read by now: a guide that fails must not lose the file.
        return text, 0
    return date_places.placed(text, guide)


def second_look(read_page: PageReader, png: bytes) -> str | None:
    """Read the top of a page again; None when no answer came in time.

    The pages are read by now: a late second look must not lose the file.
    """
    try:
        return read_page(top_of_page(png))
    except OcrTimeoutError:
        return None


def plain_word(text: str) -> str:
    """A text with case and accents set aside."""
    plain = unicodedata.normalize("NFKD", text.casefold().replace("ı", "i"))
    return "".join(c for c in plain if not unicodedata.combining(c))


def line_words(text: str) -> set[str]:
    """The words of three letters or more, case and accents aside."""
    return set(re.findall(r"\w{3,}", plain_word(text)))


def lines_missing(lines: list[str], text: str) -> list[int]:
    """The places of the lines the text does not hold.

    A line is held when at least half of its words are in the text.
    """
    seen = line_words(text)
    return [
        number
        for number, line in enumerate(lines)
        if (own := line_words(line)) and len(own & seen) * 2 < len(own)
    ]


def top_lines_missing(top: str, text: str) -> int:
    """How many lines read from the top are not in the page's text.

    The last line is left out: the cut may have gone through it.
    """
    lines = [line for line in top.splitlines() if line_words(line)]
    return len(lines_missing(lines[:-1], text))


# How many words the page's text must share, in a row, with the second
# reading for its beginning to be found there.
START_WORDS = 4


# When more than this share of the stretches to be added stand in the text
# already, the page was read whole in another order (the right column
# first) and adding them would write them twice. Measured 2026-11-28: all of
# them on three such pages, none on the twenty pages that had lost a start.
HELD_SHARE = 0.2


def held_share(added: str, text: str) -> float:
    """The share of a text's stretches of words another text holds."""
    want = [plain_word(w) for w in re.findall(r"\w+", added)]
    have = [plain_word(w) for w in re.findall(r"\w+", text)]
    mine = [
        tuple(want[n : n + START_WORDS])
        for n in range(len(want) - START_WORDS + 1)
    ]
    theirs = {
        tuple(have[n : n + START_WORDS])
        for n in range(len(have) - START_WORDS + 1)
    }
    return sum(s in theirs for s in mine) / len(mine) if mine else 0.0


def line_keys(text: str) -> set[tuple[str, ...]]:
    """Each line with words, as its words, case and accents aside."""
    return {
        tuple(re.findall(r"\w+", plain_word(line)))
        for line in text.splitlines()
        if line_words(line)
    }


def lines_without(text: str, keys: set[tuple[str, ...]]) -> str:
    """A text less the lines that are among the keys."""
    return "\n".join(
        line for line in text.splitlines() if not line_keys(line) & keys
    )


def repaired(top: str, text: str, column: str = "") -> str:
    """Put back the beginning a page's reading lost.

    Every skip seen was at the start of the page. The first words of the
    page's text are looked for in the second reading of the top, and what
    stands before them there is put in front, as it was read. Nothing else
    changes: when those words are not found, or nothing stands before them,
    the text stays as it is (the CV is still marked). Comparing line by line
    was tried first: a name in the header that a sentence repeats was taken
    for read. Nothing is added either when each of its lines stands in the
    text as a line of its own.

    `column` is the side column added at the end of the text. Lines of it
    that open the page are moved to the front, not copied: added as new
    they wrote the name twice, and left at the end the name was too far
    down to be found.
    """
    first = [plain_word(w) for w in re.findall(r"\w+", text)[:START_WORDS]]
    if len(first) < START_WORDS:
        return text
    found = list(re.finditer(r"\w+", top))
    plain = [plain_word(m.group(0)) for m in found]
    for at in range(len(plain) - START_WORDS + 1):
        if plain[at : at + START_WORDS] != first:
            continue
        if at == 0:
            return text
        # From the line the match opens, not from the middle of one.
        cut = top.rfind("\n", 0, found[at].start()) + 1
        before = top[:cut].rstrip()
        # A rule of signs or a stray mark is not a part of the page lost.
        if not line_words(before):
            return text
        opening = line_keys(before)
        # Otherwise what the text holds further down is not lost either.
        if not (column and opening <= line_keys(column)) and (
            held_share(before, text) > HELD_SHARE or opening <= line_keys(text)
        ):
            return text
        if column:
            page = text.removesuffix(column)
            text = f"{page}{lines_without(column, opening)}"
        return f"{before}\n{text}".rstrip("\n")
    return text


def checked_page(
    read_page: PageReader, png: bytes, text: str, column: str = ""
) -> tuple[str, bool]:
    """Hold a page's text against a second look at its top.

    Either sign marks the page: lines the text lacks, or something standing
    before its first words. Counting lines alone missed a lost name whose
    words the e-mail address repeats. Lines only moved to the front from the
    added column do not mark it: nothing was lost.

    Returns:
        The text, a lost beginning put back, and whether to mark the CV
        (also when the second look got no answer).
    """
    top = second_look(read_page, png)
    if top is None:
        return text, True
    mended = repaired(top, text, column)
    added = line_keys(mended) - line_keys(text)
    missing = top_lines_missing(top, text)
    return mended, bool(added) or missing >= config.OCR_TOP_LINES


def read_cv(data: bytes, read_page: PageReader = recognise_page) -> OcrResult:
    """Turn a CV file into text, and say when a page was read in part.

    The result says `partly_read` when a page was answered only in halves,
    or when a second look says so (`checked_page`), which also puts a lost
    beginning back. A person should look at such a CV. It says
    `dates_apart` when a range of dates stands apart from every job after
    the guide (`dates_placed`), so a job's years may be unknown.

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
    answers = [read_page_image(read_page, png) for png in pages]
    texts = [text for text, _, _ in answers]
    partly = any(halved for _, halved, _ in answers)
    if not any(t.strip() for t in texts):
        raise NoTextError("no text was found in the file")
    for number, png in enumerate(pages):
        column = answers[number][2]
        texts[number], marked = checked_page(
            read_page, png, texts[number], column
        )
        texts[number], _ = dates_placed(read_page, png, texts[number])
        partly = partly or marked
    apart = any(date_places.left_apart(t) for t in texts)
    text = "\n\n".join(t.strip() for t in texts if t.strip())
    seconds = time.perf_counter() - started
    return OcrResult(text, len(pages), seconds, partly, apart)
