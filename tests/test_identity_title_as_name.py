"""A job title at the top of a CV with no name is not cut as a name.

Found on 2026-11-27 in a public resume with no identity: "Oracle DBA" at
the top was taken for the name, and "Oracle" went from the jobs and the
skills line. A guessed name no e-mail address bears, with a word the CV
lists as a skill, is not a name the system can believe: nothing is cut for
it and the CV waits for a person.
"""

import pytest

from src.identity import detect

WORK = (
    "Oracle DBA, 2013 - 2016\n"
    "Oracle Production Support, 2010 - 2013\n"
    "Skills: Oracle Database Administration, Installation\n"
)


@pytest.mark.parametrize(
    "top",
    ("Oracle DBA", "Salesforce Admin", "Kafka Wrangler", "Excel Wizard"),
)
def test_a_title_with_a_listed_skill_stays(top: str) -> None:
    word = top.split()[0]
    work = WORK.replace("Oracle", word)
    result = detect.separate(f"{top}\n{work}")
    assert work in result.content and top in result.content
    assert result.status == detect.UNCERTAIN
    assert result.identity.name is None


def test_a_word_of_a_skills_section_counts() -> None:
    text = (
        "Tableau Guru\nSummary line here\nSkills\nTableau, SQL\n"
        "Education\nBSc, 2012\n"
    )
    result = detect.separate(text)
    assert "Tableau, SQL" in result.content
    assert result.status == detect.UNCERTAIN


def test_the_name_below_such_a_title_is_taken() -> None:
    result = detect.separate(f"Oracle DBA\nZerrin Kavaklı\n{WORK}")
    assert result.identity.name == "Zerrin Kavaklı"
    assert "Kavaklı" not in result.content and "Oracle DBA," in result.content


def test_an_e_mail_that_bears_it_keeps_the_name() -> None:
    """A person with a studio of their own name is still found."""
    text = (
        "Zerrin Kavaklı\nzerrin.kavakli@example.com\n"
        "Kavaklı Design, 2019 - 2021\n"
    )
    result = detect.separate(text)
    assert result.status == detect.GUESSED
    assert "Kavaklı" not in result.content


@pytest.mark.parametrize(
    "line",
    (
        "Kavaklı Design, 2019 - 2021",
        "Zerrin led the migration, 2019 - 2021",
    ),
)
def test_a_name_in_a_dated_line_is_still_cut(line: str) -> None:
    """A real name may stand in a job line; that is no reason to doubt it."""
    result = detect.separate(f"Zerrin Kavaklı\n{line}\n{WORK}")
    assert "Kavaklı" not in result.content and "Zerrin" not in result.content
    assert "2019 - 2021" in result.content


def test_a_month_in_a_date_does_not_count() -> None:
    text = "Robert May\nSkills: SQL\nAnalyst, Acme, May 2019 - May 2021\n"
    result = detect.separate(text)
    assert result.identity.name == "Robert May"


def test_a_typed_name_is_cut_as_before() -> None:
    result = detect.separate(
        f"Zerrin Kavaklı\nKavaklı Design, 2019 - 2021\n{WORK}",
        detect.Known("Zerrin Kavaklı"),
    )
    assert result.status == detect.CONFIRMED
    assert "Kavaklı" not in result.content and WORK in result.content
