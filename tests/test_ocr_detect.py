"""The three ways to notice a part written twice; no model runs."""

from PIL import Image, ImageDraw

from eval import ocr_detect

RUN = " ".join(f"word{n}" for n in range(ocr_detect.RUN))


def test_a_long_run_written_again_is_seen() -> None:
    assert ocr_detect.twice_in_text(f"{RUN} and then {RUN}")
    assert not ocr_detect.twice_in_text(f"{RUN} and then word0 word1")


def test_more_words_than_the_second_reading() -> None:
    assert ocr_detect.beyond(f"{RUN} {RUN}", RUN)
    assert not ocr_detect.beyond(RUN, f"{RUN} extra")


def test_the_room_grows_with_the_lines() -> None:
    page = Image.new("RGB", (600, 400), "white")
    draw = ImageDraw.Draw(page)
    draw.rectangle((50, 50, 249, 69), fill="black")
    one = ocr_detect.text_room(page)
    draw.rectangle((50, 100, 249, 119), fill="black")
    assert ocr_detect.text_room(page) > 1.9 * one > 0


def test_the_gap_between_columns_is_no_text() -> None:
    page = Image.new("RGB", (600, 100), "white")
    draw = ImageDraw.Draw(page)
    draw.rectangle((0, 20, 99, 39), fill="black")
    draw.rectangle((500, 20, 599, 39), fill="black")
    assert ocr_detect.text_room(page) < 11


def test_the_report_counts_caught_and_wrong() -> None:
    rows = [
        {"twice": True, "layout": "double", "A": True, "B": False, "C": True},
        {
            "twice": False,
            "layout": "double",
            "A": True,
            "B": False,
            "C": False,
        },
    ]
    got = ocr_detect.report(rows)
    assert (
        "| A and C: suspected by A, confirmed by C | 2 | 1 | 1 | 1 | 0 |"
        in got
    )
