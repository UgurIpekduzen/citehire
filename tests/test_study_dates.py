"""The dates of a study stay a study's on a CV cut or glued by its reading."""

from datetime import date

import pytest

from eval import years_read
from src.knowledge import experience

TODAY = date(2026, 11, 30)
JOB = "Data Scientist, Quartz Telecom 2025 - present"


def total(text: str) -> float:
    return experience.years_shown(text, TODAY).years


def test_a_cut_study_date_is_not_work() -> None:
    cv = f"{JOB}\n\nEDUCATION\nMSc Data Science, Riverside University,"
    assert total(f"{cv}\n2022 - 2024") == 1


def test_a_cut_job_date_still_counts() -> None:
    assert total("Data Scientist, Quartz Telecom,\n2022 - 2024") == 2


@pytest.mark.parametrize(
    "degree",
    ["BSc Maths", "B. S. in Maths", "Master of Science", "Diploma"],
)
def test_a_degree_glued_to_a_summary_stays_a_study(degree: str) -> None:
    line = f"{degree}, Lake University, 2015 - 2019 DevOps engineer now"
    assert not experience.jobs_in(line, TODAY)


@pytest.mark.parametrize(
    "line",
    [
        "Hillside College 2015 - 2019, Teacher",
        "Teaching assistant, MSc programme 2015 - 2019",
        "Developer, Degree Works Ltd 2015 - 2019",
        "BSc Maths 2010 - 2014   Software Developer 2015 - 2019",
    ],
)
def test_a_job_beside_study_words_still_counts(line: str) -> None:
    assert [j.end - j.start for j in experience.jobs_in(line, TODAY)] == [4]


@pytest.mark.parametrize(
    "line",
    [
        "PhD Programme Officer 2015 - 2019",
        "M.S. Logistics 2015 - 2019",
        "B. A. Consulting Group 2015 - 2019",
    ],
)
def test_a_job_the_first_rule_lost_counts(line: str) -> None:
    """The date pattern took the title's last word, and initials a degree."""
    assert total(line) == 4


@pytest.mark.parametrize("title", ["IT Support", "Head of Marketing"])
def test_a_job_at_a_university_keeps_cut_dates(title: str) -> None:
    assert total(f"{title}, Lake University\n2015 - 2019") == 4


def test_a_dotted_degree_in_a_field_is_a_study() -> None:
    line = "B. S. in Maths, Lake University, 2015 - 2019 DevOps engineer now"
    assert not experience.jobs_in(line, TODAY)


def test_the_read_report_counts_what_differs() -> None:
    rows = {"read from PDF": [("F01", "SQL", 6.0, 2.0), ("F01", "x", 1, 1)]}
    got = years_read.report(rows)
    assert "| read from PDF | 2 | 11 | 1 | 0 | 1 |" in got
    assert "F01, SQL: typed 6.0, counted 2.0" in got


def test_the_kept_texts_are_compared_by_source() -> None:
    item = {"id": "F01-noisy", "variant": "noisy", "cells": []}
    item["text"] = "Analyst, Acme 2020 - 2022"
    read = {f"F01|noisy|{x}": item["text"] for x in ("single", "double")}
    rows = years_read.compared([item], read)
    assert [len(rows[s]) for s in years_read.SOURCES] == [1, 1, 2]
    assert not any(years_read.differing(r) for r in rows.values())
