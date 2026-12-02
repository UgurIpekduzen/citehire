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


ACME = (
    "Backend Developer, Acme Systems, 2019-present\n"
    "Software Developer, Bright Labs, 2016-2019\n"
    "Studied computer science\n"
    "Skills: Python, PostgreSQL, Docker, REST APIs\n"
)


def scoped(text: str, scope: str) -> float | None:
    found = experience.years_for(text, scope, TODAY)
    return None if found is None else found.years


def test_an_employer_gets_its_own_years() -> None:
    assert scoped(ACME, "Acme Systems") == 7
    assert scoped(ACME, "Bright Labs") == 3


def test_a_role_gets_the_years_of_its_jobs() -> None:
    assert scoped(ACME, "backend") == 7


def test_a_skill_only_in_a_list_has_no_years() -> None:
    """The skills line is not a job: the count is unknown, not ten."""
    assert scoped(ACME, "Python") is None
    assert scoped(ACME, "Docker") is None


def test_a_skill_named_in_a_bullet_gets_that_jobs_years() -> None:
    text = (
        "Data Engineer, Acme, 2020 - present\n"
        "- Built Kubernetes pipelines\n"
        "- Wrote Spark jobs\n"
        "\n"
        "Analyst, Bright, 2016 - 2020\n"
        "- Wrote SQL reports\n"
    )
    assert scoped(text, "Kubernetes") == 6
    assert scoped(text, "SQL") == 4


def test_a_scope_nothing_names_has_no_years() -> None:
    assert scoped(ACME, "Go") is None


def test_experience_alone_is_the_whole_cv() -> None:
    assert scoped(ACME, "professional experience") == 10


def test_overlapping_jobs_that_name_it_count_once() -> None:
    text = (
        "Python Developer, A, 2018 - 2022\nPython Developer, B, 2020 - 2024\n"
    )
    assert scoped(text, "Python") == 6


def test_a_stated_figure_on_a_line_that_names_it_counts() -> None:
    assert scoped("Data engineer, 5 years. Spark and SQL.", "Spark") == 5
    assert scoped("Data engineer, 5 years. Spark and SQL.", "Go") is None


def test_a_turkish_cv_is_read_the_same_way() -> None:
    text = (
        "Backend Geliştirici, Acme Sistemleri, 2019 - günümüz\n"
        "- Python ile servisler yazdı\n"
    )
    assert scoped(text, "Acme") == 7


def test_the_two_column_layout_keeps_a_job_with_its_bullets() -> None:
    text = (
        "BSc Mathematics, City University, 2012 - 2016        "
        "QA Engineer, Tide 2021 - present\n"
        "Skills: Jira, SQL        * Wrote Selenium suites\n"
        "                         Test Analyst, Fjord 2019 - 2021\n"
        "                         - Checked APIs with Postman\n"
    )
    assert scoped(text, "Selenium") == 5
    assert scoped(text, "Postman") == 2
    assert scoped(text, "Jira") is None


def test_the_breakdown_lists_each_job() -> None:
    text = experience.breakdown(ACME, TODAY)
    assert "Acme Systems: 2019 to 2026 (7 years)" in text
    assert "Bright Labs: 2016 to 2019 (3 years)" in text
    assert "not from the whole count" in text


def test_one_job_needs_no_breakdown() -> None:
    assert experience.breakdown("Analyst, Acme, 2019 - 2023\n", TODAY) == ""


def test_the_summary_holds_the_whole_count_and_the_jobs() -> None:
    text = experience.summary(ACME, TODAY)
    assert "10 years" in text and "By job:" in text


def test_one_dated_job_takes_the_skills_the_cv_names_elsewhere() -> None:
    text = (
        "Models churn with Python.\n"
        "Junior Data Scientist, Quartz, 2025 - present\n"
        "- Built a churn model\n"
        "Skills: Python, SQL\n"
    )
    assert scoped(text, "Python") == 1


def test_two_jobs_do_not_take_a_skill_only_in_the_list() -> None:
    assert scoped(ACME, "Python") is None


def test_near_forms_of_a_word_are_the_same_word() -> None:
    assert experience.same_word("accountant", "accounting")
    assert experience.same_word("manager", "management")
    assert experience.same_word("pyspark", "spark")
    assert not experience.same_word("django", "go")
    assert not experience.same_word("javascript", "java")


def test_a_plural_or_a_verb_form_is_the_same_word() -> None:
    assert experience.same_word("leads", "lead")
    assert experience.same_word("agents", "agent")
    assert not experience.same_word("is", "go")


def test_the_jobs_a_question_names_are_counted() -> None:
    assert experience.years_of(ACME, ["Bright Labs"], TODAY) == 3


def test_a_name_no_job_holds_counts_nothing() -> None:
    """Until 2026-11-30 this left a yes standing."""
    assert experience.years_of(ACME, ["Python"], TODAY) == 0


def test_no_name_counts_the_whole_cv() -> None:
    whole = experience.years_shown(ACME, TODAY).years
    assert experience.years_of(ACME, [], TODAY) == whole


def test_two_names_need_a_job_that_holds_both() -> None:
    cv = "Developer, Acme 2016 - 2019\n- Wrote SQL\n\nCook, Birk 2019 - 2022"
    assert experience.years_of(cv, ["SQL", "Acme"], TODAY) == 3
    assert experience.years_of(cv, ["SQL", "Birk"], TODAY) == 0


WRAPPED = """Analysis: SQL, Excel    Senior Data Analyst, Harbor Retail
Group 2022 - present
- Built dashboards
Data Analyst, Cedar Logistics
2020 - 2022
- Cleaned data in Excel and SQL
"""


def test_a_title_cut_before_its_dates_is_put_back() -> None:
    lines = experience.unwrap(WRAPPED)
    assert any("Harbor Retail Group 2022 - present" in line for line in lines)


def test_a_title_with_its_dates_on_the_next_line_is_joined() -> None:
    lines = experience.unwrap(WRAPPED)
    assert any("Data Analyst, Cedar Logistics 2020 - 2022" in x for x in lines)


def test_a_list_item_is_not_joined_to_the_dates_after_it() -> None:
    text = "- Built dashboards\nAcme 2018 - 2020\n"
    assert experience.unwrap(text) == [
        "- Built dashboards",
        "Acme 2018 - 2020",
    ]


def test_a_sentence_is_not_joined_to_the_dates_after_it() -> None:
    text = "Worked on many things.\nAcme 2018 - 2020\n"
    assert len(experience.unwrap(text)) == 2


def test_a_heading_is_not_joined_to_the_dates_after_it() -> None:
    text = "Education\nUniversity 2010 - 2014\n"
    assert len(experience.unwrap(text)) == 2


def test_a_line_with_its_own_title_is_left_alone() -> None:
    text = "Backend Developer, Acme Systems 2019 - present\n"
    assert experience.unwrap(text) == [
        "Backend Developer, Acme Systems 2019 - present"
    ]


def test_the_years_of_a_role_survive_a_cut_title() -> None:
    text = (
        "Senior Accountant, Ironwood\nManufacturing 2018 - present\n"
        "Accountant, Summit Services\n2014 - 2018\n"
    )
    today = date(2026, 11, 22)
    shown = experience.years_for(text, "accountant", today)
    assert shown is not None and shown.years >= 12


# The way the OCR model broke the lines of a framed page (2026-11-27).
BROKEN = (
    (
        "BSc, Gray University, 2002 - 2006    Web Developer with 20 years of\n"
        "experience. Works with HTML5 and CSS3.\n"
        "Web Developer, Schroeder Inc 2010 - present\n"
        "Project: a guide for the team    Used it daily\n",
        "HTML5",
        20,
    ),
    (
        "Frontend Developer, Pixel Mill 2024 -\npresent\n"
        "Tools: React, Jest, Figma\n",
        "React",
        2,
    ),
    (
        "Database Analyst with 5\nyears of experience. Works with Install\n"
        "and Configure.\n",
        "Install",
        5,
    ),
    (
        "Analyst, Larson-King 2010\n- 2015\n- Wrote reports in Python\n",
        "Python",
        5,
    ),
    (
        "Database Analyst with 5 years of experience. Works with\n"
        "Install and Configure.\n",
        "Install",
        5,
    ),
)


@pytest.mark.parametrize(("text", "skill", "expected"), BROKEN)
def test_years_across_a_wrapped_line(
    text: str, skill: str, expected: int
) -> None:
    """A sentence or a range of dates cut at the page's edge counts."""
    shown = experience.years_for(text, skill, date(2026, 11, 27))
    assert shown is not None and shown.years == expected


@pytest.mark.parametrize(
    "text",
    (
        "Skills\npython, sql\n",
        "Led the team.\nowned releases\n",
        "- Built APIs\no Wrote tests\n",
        "Developer, Acme 2019 - 2021\n\nused daily\n",
    ),
)
def test_lines_that_are_not_wrapped_stay_apart(text: str) -> None:
    assert experience.unwrap(text) == text.splitlines()
    assert experience.sentences(text) == text.splitlines()


def test_a_degree_does_not_become_a_job() -> None:
    """The summary under a degree's line must not be joined to it for the
    jobs: its "Developer" would make the study a job and its years count.
    """
    text = (
        "Information Systems, Gray University,\n2010 - 2014\n"
        "senior Java Developer with 3 years of experience.\n"
        "Java Developer, Miller Inc 2015 - 2017\n- Used Java\n"
    )
    shown = experience.years_for(text, "Java", date(2026, 11, 27))
    assert shown is not None and shown.years == 3


def test_only_the_date_is_taken_from_a_cut_range() -> None:
    """The read page lost the gap between two columns: what follows the
    year is not part of the degree's line.
    """
    text = (
        "Master of Science in Information\n"
        "Systems, Gray University, 2010\n"
        "- 2014 Senior Java Developer with\n"
        "3 years of experience. Works with Java\n"
        "Java Developer, Miller Inc 2015 - 2017\n- Used Java\n"
    )
    assert "Systems, Gray University, 2010 - 2014" in experience.unwrap(text)
    shown = experience.years_for(text, "Java", date(2026, 11, 27))
    assert shown is not None and shown.years == 3


JOBS_APART = (
    "Systems Analyst, Acme   Sep 2018 - Sep 2020\n- Built reports\n\n"
    "Cook, Zenith   Jan 2014 - Jan 2016\n- Cooked"
)


def test_a_date_a_wide_blank_away_keeps_its_job() -> None:
    """Three spaces made the title another column and the role unknown."""
    got = experience.years_for(JOBS_APART, "Systems Analyst", date(2026, 1, 1))
    assert got is not None and got.years == 2


@pytest.mark.parametrize("gap", ["   ", "\t"])
def test_a_degree_a_wide_blank_away_is_not_work(gap: str) -> None:
    text = (
        f"Cook, Zenith{gap}2018 - 2020\n\nBSc, Lake University{gap}2012 - 2016"
    )
    assert experience.years_shown(text, date(2026, 1, 1)).years == 2


def test_a_date_at_the_left_keeps_its_job() -> None:
    text = (
        "Sep 2018 - Sep 2020   Welder, Ironworks\n- Welded\n\n"
        "Jan 2012 - Jan 2015   Driver, Haulage\n- Drove"
    )
    got = experience.years_for(text, "Welder", date(2026, 1, 1))
    assert got is not None and got.years == 2


def test_two_columns_of_words_stay_apart() -> None:
    """A skill beside a date is not given that job's years."""
    text = (
        "Python        Sep 2018 - Sep 2020\nSQL           Cook, Zenith\n"
        "Excel         - Cooked\n\nBaker, Mill Lane 2010 - 2011\n- Baked"
    )
    assert experience.years_for(text, "Python", date(2026, 1, 1)) is None
    assert experience.close_date_gaps(text) == text


@pytest.mark.parametrize(
    "line", ["Cook      Zenith", "2018 - 2020", "Rooms 12      2018 - 2020 on"]
)
def test_other_lines_are_not_touched(line: str) -> None:
    assert experience.close_date_gaps(line) == line


@pytest.mark.parametrize(
    ("line", "label"),
    [
        (
            "Developer, Northwind Tech   2020 - 2026",
            "Developer, Northwind Tech",
        ),
        ("Developer, Northwind Tech 2020 - 2026", "Developer, Northwind Tech"),
        ("Analyst, Cedar Sep 2020 - Sep 2022", "Analyst, Cedar"),
        ("Analyst, Cedar   03/2020 - 05/2022", "Analyst, Cedar"),
    ],
)
def test_a_job_keeps_the_whole_name(line: str, label: str) -> None:
    """The word before a year was taken for a month and cut."""
    assert experience.jobs_in(line, date(2026, 1, 1))[0].label == label


@pytest.mark.parametrize("word", ["Python", "Chess", "Ankara", "Maya"])
def test_a_word_that_is_no_month_opens_no_range(word: str) -> None:
    match = experience.SPAN.search(f"{word}   2018 - 2020")
    assert match.group(0) == "2018 - 2020"


@pytest.mark.parametrize(
    "text",
    [
        "Sept. 2018 - Dec. 2020",
        "März 2018 - Mai 2020",
        "avril 2018 - août 2020",
        "Ocak 2018 - Haziran 2020",
    ],
)
def test_a_listed_month_opens_a_range(text: str) -> None:
    assert experience.SPAN.search(text).group(0) == text


@pytest.mark.parametrize("years", ["2018 - 2020", "Sep 2018 - Sep 2020"])
def test_a_title_over_company_and_city(years: str) -> None:
    """A job's title beside the date keeps it, whatever stands below."""
    text = (
        f"Systems Analyst   {years}\nAcme   Ankara\n- Built\n\n"
        "Baker, Mill Lane 2010 - 2011"
    )
    got = experience.years_for(text, "Systems Analyst", date(2026, 1, 1))
    assert got is not None and got.years == 2


def test_a_range_cut_after_a_wide_blank_keeps_its_job() -> None:
    text = "Operations Lead, Orchard Labs    2020 -\n2021\n- Planned"
    (job,) = experience.jobs_in(text, date(2026, 1, 1))
    assert job.label == "Operations Lead, Orchard Labs"


@pytest.mark.parametrize(
    ("upper", "lower", "expected"),
    [
        ("2024 - present", "2021 - 2023", 4),
        ("2020 - halen", "2016 - 2019", 9),
        ("2022 - günümüz", "\n2018 - 2021", 7),
        ("2023 - present", "2025 - current", 3),
        ("2022 - ongoing", "2017 - 2020", 3),
    ],
)
def test_ranges_one_under_another(upper: str, lower: str, expected: int):
    """An open end was taken for a month of the year on the next line."""
    text = f"Analyst, Acme\n- Wrote\n\n{upper}\n{lower}"
    assert experience.years_shown(text, date(2026, 11, 30)).years == expected


@pytest.mark.parametrize("month", ["Haziran", "Dezember", "Sept."])
def test_a_listed_month_may_end_the_line(month: str) -> None:
    """The reading may cut a listed month from its year."""
    text = f"Analyst, Acme Mar 2018 - {month}\n2021"
    assert experience.years_shown(text, date(2026, 11, 30)).years == 3
