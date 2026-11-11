import time

from eval import progress


def test_the_line_says_done_total_time_spent_and_time_left() -> None:
    started = time.monotonic() - 60
    text = progress.line("cards", 3, 12, started)
    assert text.startswith("progress cards: 3/12, 0:01:0")
    assert "about 0:03:0" in text


def test_nothing_done_yet_gives_no_estimate() -> None:
    assert "about 0:00:00 left" in progress.line("x", 0, 5, time.monotonic())


def test_a_duration_is_written_as_hours_minutes_seconds() -> None:
    assert progress.clock(3725) == "1:02:05"
