"""A requirement not met is asked again with the sections reversed."""

import json

from src.knowledge import ollama, requirement_match
from src.knowledge.job_posting import Requirement

REQ = [Requirement(skill="Python", importance="required", quote="Python")]
QUOTE = "Built APIs in Python daily"
SECTIONED = f"Jane\n\nSkills\nSQL\n\nExperience\n{QUOTE}\n"
FLAT = f"Jane, developer. {QUOTE}.\n"


def reading_order(messages: list[dict]) -> str:
    """Tell which section comes first in the CV a prompt carries."""
    text = " ".join(m["content"] for m in messages)
    return (
        "skills" if text.index("Skills") < text.index("Experience") else "ex"
    )


class Judge:
    """A chat that finds the skill only when Experience comes first."""

    def __init__(self) -> None:
        self.calls = 0

    def __call__(self, messages, schema, *args, **kwargs):
        self.calls += 1
        if "Experience" in " ".join(m["content"] for m in messages):
            seen = reading_order(messages)
        else:
            seen = "skills"
        found = {"status": "met", "quote": QUOTE}
        none = {"status": "unknown", "quote": ""}
        body = found if seen == "ex" else none
        return ollama.ChatResult(json.dumps(body), 10, 5, 0.1)


def test_a_loss_is_taken_back_in_the_other_order() -> None:
    chat = Judge()
    result = requirement_match.judge_each(REQ, SECTIONED, chat)
    assert result.judgements[0].status == "met"
    assert result.calls == 2


def test_it_can_be_switched_off() -> None:
    chat = Judge()
    result = requirement_match.judge_each(REQ, SECTIONED, chat, reorder=False)
    assert result.judgements[0].status == "unknown"
    assert result.calls == 1


def test_a_cv_with_no_heading_is_asked_once() -> None:
    chat = Judge()
    result = requirement_match.judge_each(REQ, FLAT, chat)
    assert result.calls == 1
