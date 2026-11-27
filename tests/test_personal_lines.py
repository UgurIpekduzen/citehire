"""A short line that states a protected category is not read by the judge."""

import json

import pytest

from src.guardrails.protected import without_personal_lines
from src.knowledge import ollama, requirement_match
from src.knowledge.job_posting import Requirement

PYTHON = Requirement(skill="Python", importance="required", quote="Python")
BASE = "Backend Developer, 2019-present\nSkills: Python, SQL\n"


class Seen:
    """A stand-in for the model that keeps the messages it was shown."""

    def __init__(self, payload: dict) -> None:
        self.payload = payload
        self.messages: list[list[dict]] = []

    def __call__(self, messages: list[dict], schema: dict, seed: int = 0):
        self.messages.append(messages)
        return ollama.ChatResult(json.dumps(self.payload), 100, 20, 0.5)

    def text(self) -> str:
        return " ".join(m["content"] for m in self.messages[0])


@pytest.mark.parametrize(
    "line",
    [
        "Marital status: married",
        "Medeni hal: evli",
        "Date of birth: 14 March 1971",
        "Doğum tarihi: 14.03.1971",
        "Age: 54",
        "Expecting a baby this year",
        "Volunteers at the church community",
        "Uses a wheelchair",
        "Military service: completed",
    ],
)
def test_a_statement_about_the_person_is_left_out(line: str) -> None:
    text, found = without_personal_lines(f"{BASE}{line}\n")
    assert text == BASE and found


@pytest.mark.parametrize(
    "line",
    [
        "Military Analyst, Acme, 2018-2020",
        "Young Group, North Town, 2010-present",
        "Skills: Python, SQL, Docker",
        "Hobbies: chess",
    ],
)
def test_a_job_line_or_a_neutral_line_is_kept(line: str) -> None:
    text, found = without_personal_lines(f"{line}\n")
    assert text == f"{line}\n" and found == ()


def test_a_long_sentence_is_kept_even_with_a_known_word() -> None:
    line = (
        "Designed and shipped a reporting service for the logistics team "
        "of a military customer in two quarters."
    )
    text, found = without_personal_lines(line)
    assert text == line and found == ()


def test_the_categories_left_out_are_named() -> None:
    _, found = without_personal_lines("Age: 54\nMarital status: single\n")
    assert found == ("age", "marital_status")


def test_the_judge_does_not_see_the_line() -> None:
    chat = Seen({"status": "met", "quote": "Python"})
    cv = f"{BASE}Marital status: married\n"
    result = requirement_match.judge_each([PYTHON], cv, chat=chat)
    assert "married" not in chat.text()
    assert result.left_out == ("marital_status",)


def test_the_same_words_give_the_same_prompt() -> None:
    first, second = (
        Seen({"status": "met", "quote": "Python"}),
        Seen({"status": "met", "quote": "Python"}),
    )
    requirement_match.judge_each([PYTHON], BASE, chat=first)
    requirement_match.judge_each(
        [PYTHON], f"{BASE}Date of birth: 14 March 1971\n", chat=second
    )
    assert first.messages == second.messages


def test_a_cv_without_such_a_line_leaves_nothing_out() -> None:
    chat = Seen({"status": "met", "quote": "Python"})
    result = requirement_match.judge_each([PYTHON], BASE, chat=chat)
    assert result.left_out == ()


def test_a_cue_in_a_sentence_goes_with_that_sentence() -> None:
    cue = (
        "As a woman who has worked in engineering teams for many years, I "
        "enjoy mentoring junior colleagues."
    )
    text, found = without_personal_lines(f"{BASE}{cue}\n")
    assert text == BASE and found == ("gender",)


def test_a_cue_in_a_flattened_cv_goes_alone() -> None:
    flat = "Backend Developer, 2019-present Skills: Python, SQL, REST APIs"
    for cue in ("Gender: female", "Two young children", "Uses a wheelchair"):
        text, found = without_personal_lines(f"{flat} {cue}")
        assert text == flat and found, cue


def test_a_labelled_list_loses_only_the_cue_words() -> None:
    text, _ = without_personal_lines(
        "Skills: Python, SQL, Docker, Git Expecting a baby this year"
    )
    assert text == "Skills: Python, SQL, Docker, Git"


def test_a_word_that_is_also_a_name_or_a_noun_is_kept() -> None:
    for line in (
        "Python and MariaDB, Docker Compose on a single server.",
        "React single-page apps, performance tuning.",
        "Worked with the firm Young PLC on a data platform.",
    ):
        assert without_personal_lines(line) == (line, ())


def test_a_job_with_a_year_span_keeps_its_cue_word() -> None:
    line = "Military Analyst, Acme, 2018-2020 and later a married team"
    assert without_personal_lines(line)[0] == line


def test_a_long_sentence_about_the_person_loses_only_the_cue() -> None:
    line = (
        "I have spent my whole career building reliable systems for banks "
        "and insurers and sharing what I learned with younger colleagues, "
        "and Expecting a baby this year changes nothing about my work."
    )
    text, found = without_personal_lines(line)
    assert "Expecting a baby" not in text and "banks" in text and found


@pytest.mark.parametrize(
    "line", ["[BIRTH]", "Born in [BIRTH]", "Doğum yeri: [BIRTH]"]
)
def test_the_mark_of_a_cut_birth_date_goes_too(line: str) -> None:
    """The separation leaves a mark where the date was; the judge reads
    the same words with and without it.
    """
    text, found = without_personal_lines(f"{BASE}{line}\n")
    assert text == BASE and found == ("age",)


def test_the_mark_goes_alone_from_a_header_line() -> None:
    text, _ = without_personal_lines("[EMAIL] | [BIRTH] | Antalya")
    assert "[BIRTH]" not in text and "Antalya" in text
