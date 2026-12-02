"""Ranges of dates are put beside their jobs from a guide; no model."""

import pytest

from src.knowledge import date_places, ocr

FIRST = """Process Engineer, Lakeside Software
- Automated warehouse orders

Operations Lead, Harbor Group
- Rebuilt the release process

Jan 2024 - Jan 2026
Mar 2021 - Mar 2023"""

GUIDE = """Process Engineer, Lakeside Software Jan 2024 - Jan 2026
- Automated warehouse orders

Operations Lead, Harbor Group Mar 2021 - Mar 2023
- Rebuilt the release process"""


def test_dates_after_the_jobs_move_to_them() -> None:
    text, moved = date_places.placed(FIRST, GUIDE)
    assert moved == 2
    assert text.splitlines()[0].endswith("Jan 2024 - Jan 2026")
    assert text.splitlines()[3].endswith("Mar 2021 - Mar 2023")
    assert text.count("2024") == 1


def test_only_dates_leave_the_guide() -> None:
    """A name the guide read otherwise does not reach the text."""
    guide = GUIDE.replace("Process Engineer", "Process Engineer Ayla")
    text, _ = date_places.placed(FIRST, guide)
    assert "Ayla" not in text


def test_a_lost_range_is_added() -> None:
    first = "Systems Analyst, Acme Logistics\n- Migrated records"
    guide = "2018 - 2020 Systems Analyst, Acme Logistics\n- Migrated records"
    text, moved = date_places.placed(first, guide)
    assert (moved, text.splitlines()[0]) == (
        1,
        "Systems Analyst, Acme Logistics 2018 - 2020",
    )


def test_a_range_beside_its_job_stays() -> None:
    first = "2018 - 2020\nSystems Analyst, Acme Logistics"
    guide = "2018 - 2020 Systems Analyst, Acme Logistics"
    assert date_places.placed(first, guide) == (first, 0)


def test_a_range_with_words_is_not_taken() -> None:
    """A month word that is no listed month may be a name."""
    guide = "Systems Analyst, Acme Logistics 2018 - Selin 2020"
    first = "Systems Analyst, Acme Logistics"
    assert date_places.placed(first, guide) == (first, 0)


def test_two_lines_alike_take_no_range() -> None:
    first = "Analyst, Acme Labs\n- one\n\nAnalyst, Acme Labs\n- two"
    guide = "Analyst, Acme Labs 2018 - 2020"
    assert date_places.placed(first, guide) == (first, 0)


def test_a_dated_line_takes_no_other_range() -> None:
    first = "Systems Analyst, Acme Logistics 2015 - 2017\n\n2018 - 2020"
    guide = "Systems Analyst, Acme Logistics 2018 - 2020"
    assert date_places.placed(first, guide) == (first, 0)


def test_a_range_on_a_worded_line_stays() -> None:
    """It may be the job the range truly belongs to."""
    first = "Systems Analyst, Acme Logistics\n\nTutor, Hill 2018 - 2020"
    guide = "Systems Analyst, Acme Logistics 2018 - 2020"
    assert date_places.placed(first, guide) == (first, 0)


def test_a_line_that_goes_on_takes_no_range() -> None:
    """A wrapped part of a duty is no job's title."""
    first = "on a tight schedule\n\nBSc, Lakeside University\n\n2005 - 2009"
    guide = "on a tight schedule 2005 - 2009"
    assert date_places.placed(first, guide) == (first, 0)


def test_a_guide_line_of_few_words_is_skipped() -> None:
    first = "Analyst\n\n2018 - 2020"
    assert date_places.placed(first, "Analyst 2018 - 2020") == (first, 0)


def test_an_open_end_is_a_range() -> None:
    assert date_places.only_dates("Mar 2024 - present")
    assert not date_places.only_dates("2018 - Selin 2020")


def test_a_page_with_no_copy_reads_once() -> None:
    """A page with no parted rows costs no guide reading."""
    calls = []
    png = ocr.to_png(ocr.Image.new("RGB", (400, 300), "white"))
    text, moved = ocr.dates_placed(calls.append, png, "a text")
    assert (text, moved, calls) == ("a text", 0, [])


def test_dates_after_the_duties_are_apart() -> None:
    assert date_places.left_apart(FIRST)


def test_dates_placed_by_the_guide_are_not_apart() -> None:
    assert not date_places.left_apart(date_places.placed(FIRST, GUIDE)[0])


@pytest.mark.parametrize(
    "text",
    [
        "2018 - 2020\nSystems Analyst, Acme Logistics\n- Migrated records",
        "Systems Analyst, Acme Logistics\n2018 - 2020\n- Migrated records",
        "BSc, Lakeside University\n\n2005 - 2009",
    ],
)
def test_a_range_beside_a_job_is_not_apart(text: str) -> None:
    assert not date_places.left_apart(text)
