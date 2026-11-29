"""A page of two columns is read one column at a time."""

import io

from PIL import Image, ImageDraw

import config
from src.knowledge import ocr

WIDTH, HEIGHT = 1000, 1400
LEFT, RIGHT = (80, 80, 460, 1300), (540, 80, 920, 1300)
HEADER = (80, 80, 920, 240)
UNDER = [(80, 320, 460, 1300), (540, 320, 920, 1300)]


def png(*blocks: tuple[int, int, int, int]) -> bytes:
    """A white page with lines of ink in each (left, top, right, bottom)."""
    image = Image.new("RGB", (WIDTH, HEIGHT), "white")
    draw = ImageDraw.Draw(image)
    for left, top, right, bottom in blocks:
        for row in range(top, bottom, 40):
            draw.rectangle((left, row, right - 1, row + 19), fill="black")
    buffer = io.BytesIO()
    image.save(buffer, format="PNG")
    return buffer.getvalue()


def size_of(data: bytes) -> tuple[int, int]:
    """The size of a piece without its white border."""
    with Image.open(io.BytesIO(ocr.unframed(data))) as image:
        return image.size


class InTurn:
    """Answers reads one after another and keeps what it was shown."""

    def __init__(self, *answers: str | None) -> None:
        self.answers = list(answers)
        self.sizes: list[tuple[int, int]] = []

    def __call__(self, data: bytes) -> str:
        self.sizes.append(size_of(data))
        answer = self.answers.pop(0)
        if answer is None:
            raise ocr.OcrTimeoutError("no answer")
        return answer


A = "Kitchen lead catering menu planning\n"
B = "Warehouse supplier contracts review here\n"
C = "Zerrin Kavakli summary heading line\n"


def test_two_columns_are_read_left_then_right() -> None:
    reader = InTurn(A, B, A + B)
    result = ocr.read_cv(png(LEFT, RIGHT), reader)
    assert result.text == (A + B).strip() and not result.partly_read
    left, right = reader.sizes[0], reader.sizes[1]
    assert left[0] + right[0] == WIDTH and left[1] == right[1] == HEIGHT


def test_a_header_is_read_before_the_columns() -> None:
    reader = InTurn(C, A, B, C + A + B)
    result = ocr.read_cv(png(HEADER, *UNDER), reader)
    assert result.text == (C + A + B).strip() and not result.partly_read
    assert reader.sizes[0][0] == WIDTH and reader.sizes[0][1] < 400


def test_one_column_is_read_whole() -> None:
    reader = InTurn(A, A)
    ocr.read_cv(png((80, 80, 920, 1300)), reader)
    assert reader.sizes[0] == (WIDTH, HEIGHT) and len(reader.sizes) == 2


def test_a_column_with_no_answer_is_halved_and_marked() -> None:
    reader = InTurn(None, A, C, B, A + C + B)
    result = ocr.read_cv(png(LEFT, RIGHT), reader)
    assert result.partly_read
    assert result.text == (A + C + B).strip()
    assert reader.sizes[1][0] == reader.sizes[0][0] < WIDTH


def test_the_second_look_takes_the_whole_width() -> None:
    reader = InTurn(A, B, A + B)
    ocr.read_cv(png(LEFT, RIGHT), reader)
    assert reader.sizes[-1][0] == WIDTH and reader.sizes[-1][1] < HEIGHT


# A narrow column beside a wide one: too light to be cut on.
NARROW = ((80, 80, 220, 1300), (360, 80, 920, 1300))
MAIN = "Backend developer at Northwind since long\nBuilt reporting services\n"
SIDE = "Skills\nPython reporting\nEducation\nLakeside University\n"


def test_a_narrow_column_is_read_after_the_page() -> None:
    reader = InTurn(MAIN, SIDE, MAIN, SIDE, MAIN)
    result = ocr.read_cv(png(*NARROW), reader)
    assert result.text == (MAIN + SIDE).strip()
    assert reader.sizes[0] == (WIDTH, HEIGHT)
    assert reader.sizes[1][0] < WIDTH / 2


def test_a_column_the_page_holds_is_not_added() -> None:
    """Dates beside their jobs are in the whole reading already."""
    reader = InTurn(MAIN + SIDE, SIDE, MAIN, SIDE, MAIN)
    result = ocr.read_cv(png(*NARROW), reader)
    assert result.text == (MAIN + SIDE).strip()


def test_one_line_missing_of_it_adds_nothing() -> None:
    held = MAIN + "Skills\nPython reporting\nEducation\n"
    reader = InTurn(held, SIDE, held, "", MAIN)
    assert ocr.read_cv(png(*NARROW), reader).text == held.strip()


def equal_columns(count: int) -> tuple[tuple[int, int, int, int], ...]:
    """Blocks of that many columns of one weight."""
    step = 1000 // count
    return tuple(
        (n * step + 10, 80, (n + 1) * step - 40, 1300) for n in range(count)
    )


def test_four_columns_are_read_one_by_one() -> None:
    parts = ocr.column_pieces(png(*equal_columns(4)))
    assert len(parts) == config.OCR_MAX_PIECES == 4


def test_a_page_of_too_many_pieces_is_read_whole() -> None:
    """A drawn page must not ask for one model call for every strip."""
    page = png(*equal_columns(8))
    assert ocr.column_pieces(page) == [page]
    reader = InTurn(A, A)
    ocr.read_cv(page, reader)
    assert len(reader.sizes) == 2


SUMMARY = "SUMMARY\nBuilt reporting services for years\n"
CONTACTS = "Zerrin Kavakli\nCONTACT\nkavakli desk line\nSkills\n"


def test_a_column_that_opens_the_page_moves_up() -> None:
    """The name stands once, at the front, and nothing counts as lost."""
    top = CONTACTS + SUMMARY
    reader = InTurn(SUMMARY, CONTACTS, SUMMARY, "", top)
    result = ocr.read_cv(png(*NARROW), reader)
    assert result.text == (CONTACTS + SUMMARY).strip()
    assert not result.partly_read


def test_only_the_opening_lines_move_up() -> None:
    top = "Zerrin Kavakli\nCONTACT\n" + SUMMARY
    got = ocr.repaired(top, SUMMARY + CONTACTS.strip(), CONTACTS.strip())
    assert got == (
        "Zerrin Kavakli\nCONTACT\n" + SUMMARY + "kavakli desk line\nSkills"
    )


def test_a_lost_line_is_added_once_with_a_column() -> None:
    column = CONTACTS.strip()
    top = "Curriculum vitae page\nZerrin Kavakli\n" + SUMMARY
    got = ocr.repaired(top, SUMMARY + column, column)
    assert got.startswith("Curriculum vitae page\nZerrin Kavakli\nSUMMARY")
    assert got.count("Zerrin Kavakli") == 1


JOB = "Warehouse clerk at Cedar Logistics until spring\n"


def test_halves_that_hold_more_replace_the_page() -> None:
    """The page's reading went past a job; the CV is marked."""
    reader = InTurn(MAIN + SIDE, SIDE, MAIN + JOB, SIDE, MAIN)
    result = ocr.read_cv(png(*NARROW), reader)
    assert result.text == (MAIN + JOB + SIDE).strip()
    assert result.partly_read


def test_halves_with_little_more_change_nothing() -> None:
    reader = InTurn(
        MAIN + SIDE, SIDE, MAIN + "four words more here", SIDE, MAIN
    )
    result = ocr.read_cv(png(*NARROW), reader)
    assert result.text == (MAIN + SIDE).strip() and not result.partly_read


def test_late_halves_keep_the_page_and_mark_it() -> None:
    reader = InTurn(MAIN + SIDE, SIDE, None, MAIN)
    result = ocr.read_cv(png(*NARROW), reader)
    assert result.text == (MAIN + SIDE).strip() and result.partly_read


def test_halves_that_lack_the_column_get_it_again() -> None:
    reader = InTurn(MAIN, SIDE, MAIN + JOB, "", MAIN)
    result = ocr.read_cv(png(*NARROW), reader)
    assert result.text == (MAIN + JOB + SIDE).strip()


def test_words_are_counted_by_how_often() -> None:
    line = "Tested backup jobs\n"
    assert ocr.words_beyond(line * 3, line) == 6


def test_a_page_with_no_narrow_column_is_read_once() -> None:
    reader = InTurn(A, A)
    ocr.read_cv(png((80, 80, 920, 1300)), reader)
    assert len(reader.sizes) == 2
