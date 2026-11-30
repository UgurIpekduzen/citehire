"""A requirement of years is held to the count made in code."""

import json

from src.agents import critic
from src.knowledge import experience, ollama, requirement_match
from src.knowledge.job_posting import Requirement
from src.knowledge.requirement_match import Judgement

SPARK = Requirement(
    skill="Spark", importance="required", min_years=3, quote="Spark, 3 years"
)
SQL = Requirement(skill="SQL", importance="required", quote="SQL")


class Seen:
    """A stand-in for the model that answers the same and keeps its input."""

    def __init__(self, status: str, quote: str) -> None:
        self.payload = {"status": status, "quote": quote}
        self.messages: list[list[dict]] = []

    def __call__(self, messages: list[dict], schema: dict, seed: int = 0):
        self.messages.append(messages)
        return ollama.ChatResult(json.dumps(self.payload), 100, 20, 0.5)

    def text(self) -> str:
        return " ".join(m["content"] for m in self.messages[0])


def met(requirement: Requirement) -> Judgement:
    """Make a met judgement with a quote."""
    return Judgement(requirement.skill, "met", "Spark")


def shown(years: float) -> experience.Shown:
    """Make a count of years."""
    return experience.Shown(years, "dates from 2020 to 2024")


def test_a_cv_with_no_years_cannot_meet_years() -> None:
    got = requirement_match.settle_years(SPARK, met(SPARK), None, "")
    assert got.status == "unknown" and got.quote == ""
    assert "no years" in got.note


def test_fewer_years_than_asked_meet_in_part() -> None:
    got = requirement_match.settle_years(SPARK, met(SPARK), shown(1), "")
    assert got.status == "partial" and got.quote == "Spark"


def test_enough_years_leave_the_answer_alone() -> None:
    got = requirement_match.settle_years(SPARK, met(SPARK), shown(4), "")
    assert got == met(SPARK)


def test_a_partial_with_no_years_becomes_unknown() -> None:
    partial = Judgement("Spark", "partial", "Spark")
    got = requirement_match.settle_years(SPARK, partial, None, "")
    assert got.status == "unknown"


def test_the_count_never_raises_a_status() -> None:
    unknown = Judgement("Spark", "unknown", "")
    got = requirement_match.settle_years(SPARK, unknown, shown(9), "")
    assert got == unknown


def test_a_requirement_without_years_is_left_alone() -> None:
    got = requirement_match.settle_years(SQL, met(SQL), None, "")
    assert got == met(SQL)


def test_the_model_is_told_the_count_for_a_years_requirement() -> None:
    chat = Seen("met", "Spark")
    cv = "Data analyst, Spark pipelines, 2020 to 2024."
    requirement_match.judge_each([SPARK], cv, chat=chat)
    assert "Counted by the program from the CV: 4 years" in chat.text()


def test_a_requirement_without_years_gets_no_count() -> None:
    chat = Seen("met", "SQL")
    requirement_match.judge_each(
        [SQL], "Analyst, SQL, 2020 to 2024.", chat=chat
    )
    assert "Counted by the program" not in chat.text()


def test_the_model_cannot_meet_years_a_cv_does_not_show() -> None:
    chat = Seen("met", "Spark pipelines")
    cv = "Data engineer. Builds Spark pipelines."
    result = requirement_match.judge_each([SPARK], cv, chat=chat)
    assert result.judgements[0].status == "unknown"
    assert "cannot be checked" in chat.text()


def test_the_review_is_not_asked_because_of_a_years_note() -> None:
    chat = Seen("met", "Spark pipelines")
    cv = "Data engineer. Builds Spark pipelines."
    result = requirement_match.judge_each([SPARK], cv, chat=chat, review=True)
    assert result.calls == 1


class Asked:
    """A critic model that says supported and keeps what it was asked."""

    def __init__(self) -> None:
        self.text = ""

    def __call__(self, messages: list[dict], schema: dict):
        # A question of years is read first.
        if schema == critic.ASKED_SCHEMA:
            read = {"years": 3, "names": ["SQL"]}
            return ollama.ChatResult(json.dumps(read), 10, 2, 0.1)
        self.text = messages[-1]["content"]
        return ollama.ChatResult(json.dumps({"supported": True}), 10, 2, 0.1)


def test_the_critic_is_told_the_count_for_a_years_question() -> None:
    # The CV names SQL: a yes about years of a thing it never names is
    # dropped in code before the critic is asked.
    cv = "Data analyst, 2020 to 2024. SQL."
    asked = Asked()
    request = "Question: Does this candidate have 3 years of SQL?"
    reply = json.dumps({"answer": "yes", "evidence": "2020 to 2024"})
    critic.verify_reply(request, reply, [cv], check=asked)
    assert "Counted by the program from the CV: 4 years" in asked.text


def test_the_critic_is_told_nothing_for_another_question() -> None:
    cv = "Data analyst, 2020 to 2024. SQL."
    asked = Asked()
    request = "Question: Does this candidate know SQL?"
    reply = json.dumps({"answer": "yes", "evidence": "SQL"})
    critic.verify_reply(request, reply, [cv], check=asked)
    assert "Counted by the program" not in asked.text
