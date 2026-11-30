import json

import pytest

from src.knowledge import ollama, requirement_match
from src.knowledge.job_posting import Requirement

CV = (
    "Data engineer, 5 years. Writes PySpark jobs, schedules them as "
    "Apache Airflow DAGs and models tables in SQL."
)
SPARK = Requirement(
    skill="Spark", importance="required", min_years=3, quote="Spark, 3 years"
)
SQL = Requirement(skill="SQL", importance="required", quote="SQL")
RUST = Requirement(skill="Rust", importance="preferred", quote="Rust")


class FakeChat:
    """A stand-in for the model that returns the given payloads in turn."""

    def __init__(self, *payloads: object) -> None:
        self.payloads = list(payloads)
        self.calls = 0

    def __call__(self, messages: list[dict], schema: dict, seed: int = 0):
        payload = self.payloads[min(self.calls, len(self.payloads) - 1)]
        self.calls += 1
        text = payload if isinstance(payload, str) else json.dumps(payload)
        return ollama.ChatResult(text, 200, 50, 1.0)


def item(number: int, status: str, quote: str) -> dict:
    return {"requirement": number, "status": status, "quote": quote}


def test_each_asks_once_per_requirement() -> None:
    chat = FakeChat(
        {"status": "met", "quote": "Writes PySpark jobs"},
        {"status": "unknown", "quote": ""},
    )
    result = requirement_match.judge_each([SPARK, SQL], CV, chat)
    assert chat.calls == 2 and result.calls == 2
    assert [j.status for j in result.judgements] == ["met", "unknown"]
    assert result.prompt_tokens == 400 and result.seconds == 2.0


def test_each_isolates_a_bad_answer_to_one_requirement() -> None:
    chat = FakeChat(
        "broken", {"status": "met", "quote": "models tables in SQL"}
    )
    result = requirement_match.judge_each([SPARK, SQL], CV, chat)
    assert [j.status for j in result.judgements] == ["unknown", "met"]


def test_the_prompt_treats_the_cv_as_data() -> None:
    messages = requirement_match.each_messages(SPARK, CV)
    assert "ignore them" in messages[0]["content"]
    assert "1. Spark (required, at least 3 years)" in messages[1]["content"]
    assert CV in messages[1]["content"]


def test_the_quote_may_differ_in_case_and_spacing() -> None:
    chat = FakeChat({"status": "met", "quote": "MODELS  tables\nin sql"})
    result = requirement_match.judge_each([SQL], CV, chat)
    assert result.judgements[0].status == "met"


def test_an_invented_quote_makes_the_answer_unknown() -> None:
    chat = FakeChat({"status": "met", "quote": "Ten years of Spark at Google"})
    result = requirement_match.judge_each([SPARK], CV, chat)
    assert result.judgements[0].status == "unknown"
    assert result.judgements[0].quote == ""
    assert "not in CV" in result.judgements[0].note


def test_met_without_a_quote_is_not_trusted() -> None:
    chat = FakeChat({"status": "met", "quote": "  "})
    result = requirement_match.judge_each([SPARK], CV, chat)
    assert result.judgements[0].status == "unknown"
    assert "without a quote" in result.judgements[0].note


def test_unknown_keeps_no_quote() -> None:
    chat = FakeChat({"status": "unknown", "quote": "Writes PySpark jobs"})
    result = requirement_match.judge_each([SPARK], CV, chat)
    assert result.judgements[0] == requirement_match.Judgement(
        "Spark", "unknown", ""
    )


@pytest.mark.parametrize(
    "payload", ["not json", {"status": "maybe", "quote": ""}, {"quote": "x"}]
)
def test_an_answer_that_does_not_fit_gives_unknown(payload: object) -> None:
    result = requirement_match.judge_each([SPARK], CV, FakeChat(payload))
    assert result.judgements[0].status == "unknown"
    assert result.judgements[0].note == "answer not valid"


def test_review_asks_again_without_a_quote_then_unknown() -> None:
    chat = FakeChat(
        {"status": "not_met", "quote": ""},
        {"status": "unknown", "quote": ""},
    )
    result = requirement_match.judge_each([SPARK], CV, chat, review=True)
    judgement = result.judgements[0]
    assert (judgement.status, judgement.note) == ("unknown", "")
    assert judgement.first_note == "not_met without a quote"
    assert chat.calls == result.calls == 2


def test_review_can_turn_a_quoteless_answer_into_a_checked_one() -> None:
    chat = FakeChat(
        {"status": "met", "quote": ""},
        {"status": "met", "quote": "Writes PySpark jobs"},
    )
    judgement = requirement_match.judge_each(
        [SPARK], CV, chat, review=True
    ).judgements[0]
    assert judgement.status == "met" and judgement.quote
    # No note of a changed answer; the warning that the 5 years are not
    # stated for Spark stands (since 2026-11-30).
    assert judgement.note.startswith(requirement_match.APART)
    assert judgement.first_note


def test_an_untrusted_answer_keeps_both_notes() -> None:
    chat = FakeChat(
        {"status": "met", "quote": "Ten years at Google"},
        {"status": "met", "quote": ""},
    )
    judgement = requirement_match.judge_each(
        [SPARK], CV, chat, review=True
    ).judgements[0]
    assert judgement.status == "unknown"
    assert judgement.first_note == "met: quote not in CV"
    assert judgement.note == "met without a quote"


def test_review_does_not_ask_again_about_a_trusted_answer() -> None:
    chat = FakeChat({"status": "met", "quote": "Writes PySpark jobs"})
    result = requirement_match.judge_each([SPARK], CV, chat, review=True)
    assert chat.calls == result.calls == 1
    assert result.judgements[0].first_note == ""


def test_without_review_there_is_no_second_question() -> None:
    chat = FakeChat({"status": "not_met", "quote": ""})
    result = requirement_match.judge_each([SPARK], CV, chat)
    assert chat.calls == 1 and result.judgements[0].first_note == ""


def test_an_unreadable_second_answer_leaves_the_first_judgement() -> None:
    chat = FakeChat({"status": "not_met", "quote": ""}, "not json")
    judgement = requirement_match.judge_each(
        [SPARK], CV, chat, review=True
    ).judgements[0]
    assert judgement.status == "unknown"
    assert judgement.note == judgement.first_note == "not_met without a quote"


def test_the_review_shows_the_answer_and_the_fault() -> None:
    raw = requirement_match.RawJudgement(status="not_met", quote="")
    messages = requirement_match.review_messages(
        SPARK, CV, raw, "not_met without a quote"
    )
    assert messages[-2]["role"] == "assistant"
    assert '"not_met"' in messages[-2]["content"]
    assert "no quote" in messages[-1]["content"]
    assert (
        "not in the CV"
        in requirement_match.review_messages(
            SPARK, CV, raw, "met: quote not in CV"
        )[-1]["content"]
    )


def test_not_met_needs_a_quote_that_names_the_requirement() -> None:
    chat = FakeChat({"status": "not_met", "quote": "Data engineer, 5 years."})
    result = requirement_match.judge_each([RUST], CV, chat)
    got = result.judgements[0]
    assert got.status == "unknown" and "does not mention" in got.note


def test_not_met_with_a_quote_about_it_is_kept() -> None:
    cv = "Analyst. Has never worked with Rust or Go."
    chat = FakeChat({"status": "not_met", "quote": "never worked with Rust"})
    result = requirement_match.judge_each([RUST], cv, chat)
    assert result.judgements[0].status == "not_met"


def test_a_quote_about_something_else_gets_a_second_look() -> None:
    """A real quote that does not name the skill is asked about once."""
    chat = FakeChat(
        {"status": "met", "quote": "Models tables in SQL"},
        {"supported": False},
    )
    result = requirement_match.judge_each([RUST], CV, chat)
    got = result.judgements[0]
    assert got.status == "unknown" and "does not show" in got.note
    assert chat.calls == result.calls == 2


def test_a_synonym_that_the_second_look_supports_stays() -> None:
    chat = FakeChat(
        {"status": "met", "quote": "Models tables in SQL"},
        {"supported": True},
    )
    requirement = Requirement(
        skill="data modelling", importance="required", quote="modelling"
    )
    result = requirement_match.judge_each([requirement], CV, chat)
    assert result.judgements[0].status == "met"


def test_a_quote_that_names_the_skill_needs_no_second_look() -> None:
    chat = FakeChat({"status": "met", "quote": "Models tables in SQL"})
    result = requirement_match.judge_each([SQL], CV, chat)
    assert chat.calls == result.calls == 1


def test_an_unreadable_second_look_does_not_stand() -> None:
    chat = FakeChat({"status": "met", "quote": "Models tables in SQL"}, "x")
    result = requirement_match.judge_each([RUST], CV, chat)
    assert "could not be read" in result.judgements[0].note


def test_a_requirement_of_years_needs_no_second_look() -> None:
    """Its quote is often a line of dates, not a mention of the skill."""
    chat = FakeChat({"status": "met", "quote": "Writes PySpark jobs"})
    result = requirement_match.judge_each([SPARK], CV, chat)
    assert chat.calls == result.calls == 1


def test_a_longer_requirement_needs_no_second_look() -> None:
    """A soft requirement of three words is judged by meaning."""
    chat = FakeChat({"status": "met", "quote": "Models tables in SQL"})
    requirement = Requirement(
        skill="clear written reporting", importance="required", quote="r"
    )
    result = requirement_match.judge_each([requirement], CV, chat)
    assert chat.calls == result.calls == 1
    assert result.judgements[0].status == "met"


FLAT = (
    "Backend Developer, 2019-present Built REST APIs in Python. Packaged "
    "services with Docker. Software Developer, 2016-2019 Wrote Python "
    "scripts for data import."
)


PYTHON = Requirement(skill="Python", importance="required", quote="Python")


def test_a_quote_that_left_out_a_sentence_is_completed() -> None:
    quote = (
        "Backend Developer, 2019-present Built REST APIs in Python. "
        "Software Developer, 2016-2019 Wrote Python scripts for data import."
    )
    chat = FakeChat({"status": "met", "quote": quote})
    result = requirement_match.judge_each([PYTHON], FLAT, chat)
    got = result.judgements[0]
    assert got.status == "met" and "Packaged services" in got.quote
    assert "completed" in got.note


def test_a_piece_that_is_not_in_the_cv_is_still_invented() -> None:
    quote = "Built REST APIs in Python. Led a team of forty engineers."
    chat = FakeChat({"status": "met", "quote": quote})
    got = requirement_match.judge_each([PYTHON], FLAT, chat).judgements[0]
    assert got.status == "unknown" and "not in CV" in got.note


def test_pieces_in_the_wrong_order_are_not_repaired() -> None:
    quote = "Wrote Python scripts for data import. Built REST APIs in Python."
    assert requirement_match.repair_quote(quote, FLAT) is None


def test_a_single_sentence_quote_is_not_repaired() -> None:
    assert requirement_match.repair_quote("Led forty engineers.", FLAT) is None


def test_a_span_much_longer_than_the_quote_is_not_a_repair() -> None:
    long_cv = "Alpha one. " + "Filler text goes here. " * 30 + "Omega two."
    assert (
        requirement_match.repair_quote("Alpha one. Omega two.", long_cv)
        is None
    )


TWO_JOBS = (
    "Senior Developer, Acme, 2021 - present\n"
    "- Built REST APIs in Python.\n"
    "- Designed PostgreSQL schemas.\n"
    "- Packaged services with Docker.\n"
    "- Reviewed the code of five colleagues every week.\n"
    "- Taught new hires how the deployment pipeline works.\n"
    "Developer, Beta, 2019 - 2021\n"
    "- Wrote backend services in Python.\n"
)
STITCHED = "Built REST APIs in Python. Wrote backend services in Python."


def test_a_stitched_quote_is_too_far_apart_to_repair() -> None:
    assert requirement_match.repair_quote(STITCHED, TWO_JOBS) is None


def test_a_stitched_quote_keeps_one_real_sentence() -> None:
    chat = FakeChat({"status": "met", "quote": STITCHED})
    got = requirement_match.judge_each([PYTHON], TWO_JOBS, chat).judgements[0]
    assert got.status == "met"
    assert got.quote == "Built REST APIs in Python."
    assert got.note == requirement_match.LIMITED_NOTE


def test_a_kept_sentence_is_written_as_the_cv_writes_it() -> None:
    quote = "built rest apis in python. WROTE BACKEND SERVICES IN PYTHON."
    got = requirement_match.one_piece(PYTHON, quote, TWO_JOBS)
    assert got == "Built REST APIs in Python."


def test_an_ellipsis_between_the_pieces_is_allowed() -> None:
    quote = "Built REST APIs in Python. ... Wrote backend services in Python."
    got = requirement_match.one_piece(PYTHON, quote, TWO_JOBS)
    assert got == "Built REST APIs in Python."


def test_a_stitched_quote_with_an_invented_piece_stays_unknown() -> None:
    quote = "Built REST APIs in Python. Led a team of forty engineers."
    chat = FakeChat({"status": "met", "quote": quote})
    got = requirement_match.judge_each([PYTHON], TWO_JOBS, chat).judgements[0]
    assert got.status == "unknown" and "not in CV" in got.note


def test_pieces_that_do_not_name_the_skill_stay_unknown() -> None:
    quote = "Designed PostgreSQL schemas. Packaged services with Docker."
    assert requirement_match.one_piece(PYTHON, quote, TWO_JOBS) is None


def test_a_not_met_answer_is_never_limited_to_a_piece() -> None:
    chat = FakeChat({"status": "not_met", "quote": STITCHED})
    got = requirement_match.judge_each([PYTHON], TWO_JOBS, chat).judgements[0]
    assert got.status == "unknown" and "not in CV" in got.note


def test_a_limited_quote_is_not_asked_again_by_the_critic() -> None:
    """A verbatim sentence is kept; a worse second answer must not undo it."""
    stitched = {"status": "met", "quote": STITCHED}
    invented = {"status": "met", "quote": "Led a team of forty engineers."}
    chat = FakeChat(stitched, invented)
    result = requirement_match.judge_each(
        [PYTHON], TWO_JOBS, chat, review=True
    )
    got = result.judgements[0]
    assert chat.calls == 1
    assert got.status == "met" and got.quote == "Built REST APIs in Python."


# A quote over two jobs that leaves out one full stop at a line's end, as
# the model gave it on the demo (2026-11-27).
ACROSS = (
    "Built REST APIs in Python\n- Designed PostgreSQL schemas.\n"
    "Developer, Beta, 2019 - 2021\n- Wrote backend services in Python."
)


def test_a_quote_without_a_stop_at_a_line_end() -> None:
    chat = FakeChat({"status": "met", "quote": ACROSS})
    got = requirement_match.judge_each([PYTHON], TWO_JOBS, chat).judgements[0]
    assert got.status == "met"
    assert got.quote in " ".join(TWO_JOBS.split())


def test_an_invented_line_keeps_it_unknown() -> None:
    quote = "Built REST APIs in Python\n- Led forty engineers in Python"
    assert requirement_match.one_piece(PYTHON, quote, TWO_JOBS) is None


def test_a_line_wrapped_mid_sentence_is_not_cut() -> None:
    """A negation on the line above stays with its words."""
    cv = "I have never used\nPython at work.\nI write Go.\n"
    quote = "I write Go.\nI have never used\npython at work. Python daily."
    got = requirement_match.one_piece(PYTHON, quote, cv)
    assert got is None


# A word cut at its hyphen by the page's edge (2026-11-27).
HYPHEN = "Front-\nEnd Python Developer with 20 years of experience.\n"


def test_a_quote_across_a_cut_hyphen_is_found() -> None:
    """The quote kept is what the CV writes, not what the model wrote."""
    quote = "Front-End Python Developer with 20 years of experience."
    chat = FakeChat({"status": "met", "quote": quote})
    got = requirement_match.judge_each([PYTHON], HYPHEN, chat).judgements[0]
    assert got.status == "met"
    assert got.quote == " ".join(HYPHEN.split())


def test_another_word_after_a_hyphen_is_not_found() -> None:
    chat = FakeChat({"status": "met", "quote": "Front-Office Python"})
    got = requirement_match.judge_each([PYTHON], HYPHEN, chat).judgements[0]
    assert got.status == "unknown"
