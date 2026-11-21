"""Years of experience are counted in code from the dates and figures."""

from datetime import date

import pytest

from src.knowledge import experience

TODAY = date(2026, 11, 18)


def years(text: str) -> float | None:
    """Return the years a CV text shows, or None."""
    shown = experience.years_shown(text, TODAY)
    return None if shown is None else shown.years


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("Data analyst, 2020 to 2024.", 4),
        ("Python developer at Acme, 2019 - 2023.", 4),
        ("Security analyst, 2018–2020 and 2021-2023.", 4),
        ("Engineer 2019 - present", 7),
        ("Mühendis, 2022 - halen", 4),
        ("Developer, Jan 2019 - Mar 2021", 2),
        ("Developer, 03/2019 - 05/2021", 2),
    ],
)
def test_a_span_of_dates_is_counted(text: str, expected: int) -> None:
    assert years(text) == expected


def test_overlapping_spans_count_once() -> None:
    assert years("Lead 2018 - 2022. Consultant 2020 - 2024.") == 6


def test_a_gap_between_spans_is_not_counted() -> None:
    assert years("Analyst 2010 - 2012. Analyst 2020 - 2022.") == 4


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("Data analyst, 8 years. SQL.", 8),
        ("Data engineer, 1 year. Spark.", 1),
        ("Destek uzmanı, 5 yıl.", 5),
        ("Support lead, 2.5 years.", 2.5),
    ],
)
def test_a_stated_figure_is_counted(text: str, expected: float) -> None:
    assert years(text) == expected


def test_a_figure_and_its_dates_are_not_added() -> None:
    assert years("Analyst, 4 years. 2020 to 2024.") == 4


def test_the_larger_of_dates_and_figure_is_taken() -> None:
    assert years("Analyst, 10 years. Last job 2022 - 2024.") == 10


@pytest.mark.parametrize(
    "text",
    [
        "Data engineer. Builds Spark pipelines and SQL models.",
        "Security analyst. Splunk monitoring and incident response.",
        "",
    ],
)
def test_a_cv_with_no_years_shows_none(text: str) -> None:
    assert experience.years_shown(text, TODAY) is None


def test_a_backwards_or_absurd_span_is_ignored() -> None:
    assert years("Notes 2024 - 2020 and 1950 - 2025.") is None


def test_present_follows_the_day_given() -> None:
    shown = experience.years_shown("Engineer 2019 - present", date(2030, 1, 1))
    assert shown is not None and shown.years == 11


def test_the_fact_names_the_count() -> None:
    shown = experience.years_shown("Analyst, 2020 to 2024.", TODAY)
    text = experience.describe(shown)
    assert "4 years" in text and "2020 to 2024" in text


def test_the_fact_says_when_nothing_is_shown() -> None:
    assert "cannot be checked" in experience.describe(None)


def test_a_shortfall_is_said_to_be_partial() -> None:
    shown = experience.years_shown("Data engineer, 1 year.", TODAY)
    text = experience.describe(shown, 3)
    assert "fewer than the 3 years asked" in text and '"partial"' in text


def test_enough_years_add_no_shortfall_note() -> None:
    shown = experience.years_shown("Data engineer, 5 years.", TODAY)
    assert "fewer than" not in experience.describe(shown, 3)


def test_the_years_of_a_degree_are_not_experience() -> None:
    text = (
        "MSc Data Science, Riverside University, 2022 - 2024\n"
        "Junior Data Scientist, Quartz Telecom, 2025 - present\n"
    )
    shown = experience.years_shown(text, date(2026, 6, 1))
    assert shown is not None and shown.years == 1


def test_a_job_beside_a_degree_still_counts() -> None:
    text = (
        "BSc Software Engineering, Anatolia University, 2020 - 2024"
        "        Frontend Developer, Pixel Mill 2024 - present\n"
    )
    shown = experience.years_shown(text, date(2026, 6, 1))
    assert shown is not None and shown.years == 2


def test_a_scrum_master_is_a_job_not_a_degree() -> None:
    assert years("Scrum Master, Acme, 2016 - 2019") == 3


def test_an_assistant_at_a_university_is_a_job() -> None:
    text = "Research Assistant, Riverside University, 2019 - 2021"
    assert years(text) == 2


def test_a_degree_in_other_words_is_still_not_experience() -> None:
    assert (
        years("Master of Science, Riverside University, 2018 - 2020") is None
    )
    assert years("Bachelor's degree, City College, 2014 - 2018") is None
