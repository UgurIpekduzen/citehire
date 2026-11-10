"""Extract the requirements of a job posting with the local model.

The posting goes in as text; what comes out is a list of requirements,
each with its importance (required or preferred), a minimum number of
years when the posting names one, and the quote: the words of the posting
that state it. The quote is what makes an item checkable. After the model
answers, this module checks every quote against the posting and drops an
item whose quote is not in it; a model that invents a requirement is
caught here and the drop is reported, not hidden.

Two more rules are applied in code and not left to the model:

- an item whose quote touches a protected attribute (src/guardrails/
  protected.py) is moved to `excluded` with its category, so it cannot
  reach a score or a filter, and the user can be told;
- a posting too long for the context window is refused before it is sent
  (src/knowledge/ollama.py).

What is not done here: matching "Postgres" to "PostgreSQL" or deciding how
much a requirement weighs. That belongs to scoring (CITE-177).
"""

import json
import re
from collections.abc import Callable
from dataclasses import dataclass
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from src.guardrails.protected import protected_categories
from src.knowledge import ollama

Importance = Literal["required", "preferred"]

SYSTEM_PROMPT = """You extract the requirements of a job posting.

Use only what the posting says. For every requirement return:
- skill: its short name in one to four words, as the posting writes it,
  without words like "experience", "knowledge" or "skills" (the posting
  line "Hands-on Figma experience, 5 years" gives the skill "Figma";
  "Experience running payroll" gives "payroll");
- importance: "required" when the posting says it is needed (required,
  must, essential, you have, we need) or does not mark it either way;
  "preferred" when the posting calls it preferred, a plus, nice to have,
  a bonus or ideal;
- min_years: the minimum number of years the posting asks for this
  requirement, as an integer, or null when it names no number;
- quote: an exact copy of the words of the posting that state this
  requirement. Do not change, shorten or translate them.

One skill is one item. Do not merge different skills, do not add skills
the posting does not mention, and do not turn tasks of the job or facts
about the company into requirements. Also return the job title as the
posting writes it, or null if there is none."""

OUTPUT_SCHEMA = {
    "type": "object",
    "properties": {
        "title": {"type": ["string", "null"]},
        "requirements": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "skill": {"type": "string"},
                    "importance": {
                        "type": "string",
                        "enum": ["required", "preferred"],
                    },
                    "min_years": {"type": ["integer", "null"]},
                    "quote": {"type": "string"},
                },
                "required": ["skill", "importance", "min_years", "quote"],
            },
        },
    },
    "required": ["title", "requirements"],
}


class Requirement(BaseModel):
    """One requirement of a posting, with the words that state it."""

    model_config = ConfigDict(extra="forbid")

    skill: str = Field(min_length=1)
    importance: Importance
    min_years: int | None = Field(default=None, ge=0, le=60)
    quote: str = Field(min_length=1)


class ModelAnswer(BaseModel):
    """What the model is asked to return."""

    model_config = ConfigDict(extra="forbid")

    title: str | None = None
    requirements: list[Requirement]


class ExtractionError(Exception):
    """The model's answer could not be used."""


@dataclass(frozen=True)
class Dropped:
    """An item the checks removed, with the reason."""

    skill: str
    reason: str


@dataclass(frozen=True)
class Excluded:
    """An item that touches a protected attribute and is not scored."""

    requirement: Requirement
    categories: tuple[str, ...]


@dataclass(frozen=True)
class Extraction:
    """The checked result for one posting."""

    title: str | None
    requirements: tuple[Requirement, ...]
    excluded: tuple[Excluded, ...]
    dropped: tuple[Dropped, ...]
    prompt_tokens: int
    output_tokens: int
    seconds: float


Chat = Callable[..., ollama.ChatResult]


def normalise(text: str) -> str:
    """Make text comparable: collapse whitespace, ignore case and quotes."""
    flat = re.sub(r"\s+", " ", text).strip().casefold()
    return flat.replace("’", "'").replace("“", '"').replace("”", '"')


def build_messages(posting: str) -> list[dict]:
    """Make the chat messages for a posting."""
    return [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": f"Job posting:\n\n{posting}"},
    ]


def check_items(
    posting: str, answer: ModelAnswer
) -> tuple[list[Requirement], list[Excluded], list[Dropped]]:
    """Check the model's items against the posting and the protected list."""
    source = normalise(posting)
    kept: list[Requirement] = []
    excluded: list[Excluded] = []
    dropped: list[Dropped] = []
    seen: set[tuple[str, str]] = set()
    for item in answer.requirements:
        if normalise(item.quote) not in source:
            dropped.append(Dropped(item.skill, "quote is not in the posting"))
            continue
        categories = protected_categories(item.quote + " " + item.skill)
        if categories:
            excluded.append(Excluded(item, tuple(categories)))
            continue
        key = (item.skill.casefold(), item.importance)
        if key in seen:
            dropped.append(Dropped(item.skill, "repeated"))
            continue
        seen.add(key)
        kept.append(item)
    return kept, excluded, dropped


def extract(
    posting: str, chat: Chat = ollama.chat, seed: int = 0
) -> Extraction:
    """Extract and check the requirements of a posting.

    Args:
        posting: The posting text.
        chat: The function that asks the model; replaced in tests.
        seed: The sampling seed.

    Raises:
        ollama.PromptTooLongError: If the posting may not fit the window.
        ollama.TruncatedPromptError: If the server cut the prompt.
        ExtractionError: If the answer is not valid JSON of the schema.
    """
    result = chat(build_messages(posting), OUTPUT_SCHEMA, seed)
    try:
        answer = ModelAnswer.model_validate(json.loads(result.content))
    except (json.JSONDecodeError, ValidationError) as error:
        raise ExtractionError(
            f"the answer does not fit the schema: {type(error).__name__}"
        ) from error
    kept, excluded, dropped = check_items(posting, answer)
    return Extraction(
        answer.title,
        tuple(kept),
        tuple(excluded),
        tuple(dropped),
        result.prompt_tokens,
        result.output_tokens,
        result.seconds,
    )
