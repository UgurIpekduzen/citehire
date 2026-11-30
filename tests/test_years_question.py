"""A yes about years stands only on years of what is asked; no model runs."""

import json
from functools import partial

import pytest

from eval import years_question
from src.agents import critic
from src.knowledge import ollama

OFFICE = years_question.OFFICE
QUESTION = "Question: Does this candidate have 3 years of project management?"


class Reader:
    """Reads the question as told, then supports whatever is quoted."""

    def __init__(
        self, years: int, names: list[str], english: list[str] | None = None
    ) -> None:
        self.asked = {"years": years, "names": names}
        self.english = names if english is None else english
        self.questions: list[str] = []

    def __call__(self, messages: list[dict], schema: dict):
        if schema == critic.ASKED_SCHEMA:
            self.questions.append(messages[-1]["content"])
            content = json.dumps(self.asked)
        elif schema == critic.ENGLISH_SCHEMA:
            content = json.dumps({"english": self.english})
        else:
            content = json.dumps({"supported": True})
        return ollama.ChatResult(content, 1, 1, 0.0)


def fixed(answer: str, messages: list[dict], schema: dict):
    """The same answer to whatever is asked."""
    return ollama.ChatResult(answer, 1, 1, 0.0)


def verdict(model, cv: str = OFFICE, question: str = QUESTION):
    text = json.dumps({"answer": "yes", "evidence": cv.split(",")[0]})
    return critic.verify_reply(question, text, [cv], model)


def test_another_job_does_not_hold_the_yes() -> None:
    """The case it was found with: one shared word is not enough."""
    got = verdict(Reader(3, ["project management"]))
    assert got.outcome == "the jobs the question names have fewer years"


def test_the_job_asked_about_holds_it() -> None:
    cv = "Project Manager, Acme 2019 - present"
    assert verdict(Reader(3, ["project management"]), cv).outcome == "kept"


def test_the_model_reads_the_question_and_no_cv() -> None:
    model = Reader(3, ["project management"])
    verdict(model)
    assert model.questions == [
        "Question: Does this candidate have 3 years of project management?"
    ]


def test_a_question_asking_no_number_is_not_counted() -> None:
    assert verdict(Reader(0, [])).outcome == "kept"


def test_a_question_without_years_is_not_read() -> None:
    model = Reader(3, ["x"])
    got = verdict(model, question="Question: Does the candidate know SQL?")
    assert got.outcome == "kept" and model.questions == []


@pytest.mark.parametrize(
    "answer", ["not json", '{"years": 3}', '{"years": "a", "names": []}']
)
def test_an_unreadable_reading_drops_the_yes(answer: str) -> None:
    got = verdict(partial(fixed, answer))
    assert got.reply == critic.UNKNOWN_REPLY
    assert got.outcome == "critic unavailable"


def test_the_report_counts_both_ways_of_being_wrong(monkeypatch) -> None:
    monkeypatch.setattr(
        years_question,
        "asked_of",
        lambda question: critic.Asked(years=0, names=[]),
    )
    got = years_question.report()
    assert "| model | 14 of 14 | 0 of 12 |" in got
    assert "| any | 11 of 14 | 0 of 12 |" in got


DEVELOPER = "Software Developer, Acme 2018 - present"


def ask(question: str) -> str:
    return f"Question: {question}"


@pytest.mark.parametrize(
    "question",
    ["5 yrs at Acme?", "5yrs?", "5years?", "5+ yr?", "5yıl?", "5 senedir?"],
)
def test_every_spelling_of_year_is_read(question: str) -> None:
    assert critic.YEARS_WORD.search(question)


@pytest.mark.parametrize("question", ["Is the candidate senior?", "Yellow?"])
def test_another_word_is_not_a_year(question: str) -> None:
    assert not critic.YEARS_WORD.search(question)


def test_a_name_in_another_language_is_tried_in_english() -> None:
    model = Reader(5, ["yazılım geliştirici"], ["software developer"])
    got = verdict(model, DEVELOPER, ask("5 yıl yazılım geliştirici mi?"))
    assert got.outcome == "kept"


def test_no_english_is_asked_when_the_years_are_there() -> None:
    model = Reader(5, ["Acme"], ["nothing that is there"])
    got = verdict(model, DEVELOPER, ask("5 years at Acme?"))
    assert got.outcome == "kept"


@pytest.mark.parametrize(
    ("question", "status"),
    [
        ("5 years of Java or Acme?", "kept"),
        ("5 years of Java at Acme?", "short"),
        ("5 years or more of Java at Acme?", "short"),
        ("Java at Acme for 5 years, yes or no?", "short"),
    ],
)
def test_either_name_is_enough_only_when_offered(question, status) -> None:
    model = Reader(5, ["Java", "Acme"])
    got = verdict(model, DEVELOPER, ask(question))
    assert (got.outcome == "kept") == (status == "kept")


@pytest.mark.parametrize(
    ("question", "years", "kept"),
    [
        ("Less than 3 years at Acme?", 3, False),
        ("Fewer than 20 years at Acme?", 20, True),
        ("Acme'de 3 yıldan az mı?", 3, False),
        ("En az 3 yıl Acme?", 3, True),
        ("Less than 3 years of Java?", 3, False),
    ],
)
def test_fewer_than_is_held_the_other_way(question, years, kept) -> None:
    names = ["Java"] if "Java" in question else ["Acme"]
    got = verdict(Reader(years, names), DEVELOPER, ask(question))
    assert (got.outcome == "kept") == kept


def test_years_of_study_are_not_counted() -> None:
    model = Reader(4, ["computer science"])
    got = verdict(model, DEVELOPER, ask("Did they study it for 4 years?"))
    assert got.outcome == "kept"


def test_english_that_cannot_be_read_drops_the_yes() -> None:
    model = Reader(5, ["Java"])
    model.english = "not a list"
    got = verdict(model, DEVELOPER, ask("5 years of Java?"))
    assert got.outcome == "critic unavailable"
