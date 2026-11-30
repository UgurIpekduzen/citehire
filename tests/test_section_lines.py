"""A line opens another part of a CV only when it is a heading."""

from datetime import date

import pytest

from src.knowledge import experience

TODAY = date(2026, 11, 30)


@pytest.mark.parametrize(
    "line",
    [
        "Skills: Python, Docker",
        "EDUCATION",
        "Education",
        "Projects",
        "CERTIFICATES AND PROJECTS",
        "Certificate: Professional Python Programmer, 2021",
        "Studied economics at Lakeside",
        "Languages: Turkish, English",
        "  SKILLS",
    ],
)
def test_a_heading_or_label_is_a_section(line: str) -> None:
    assert experience.is_section(line)


@pytest.mark.parametrize(
    "line",
    [
        "Project Manager, Bridgeway Solutions",
        "projects",
        "Education Officer, Acme",
        "Language Teacher at a school in town",
        "Summary of the work was sent to the board",
        "skills of the team with two new colleagues",
    ],
)
def test_a_title_or_a_sentence_is_none(line: str) -> None:
    assert not experience.is_section(line)


@pytest.mark.parametrize("heading", ["EXPERIENCE", "Deneyim", ""])
def test_a_title_meets_its_dates(heading: str) -> None:
    """A heading above is not glued to it and it is not taken for one."""
    text = f"{heading}\nProject Manager, Bridgeway\n2019 - present"
    jobs = experience.jobs_in(text, TODAY)
    assert jobs[0].block.startswith("Project Manager, Bridgeway 2019")


def test_a_wrapped_word_does_not_end_a_job() -> None:
    text = "Developer, Acme 2015 - 2021\n- Led six\nprojects\n- Used .NET"
    assert ".NET" in experience.jobs_in(text, TODAY)[0].block
