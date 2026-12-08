import json

import pytest

from src.knowledge import job_posting, ollama

POSTING = """Backend Engineer

Required: Python, with at least 3 years in production.
Preferred: Terraform.
Male candidates are preferred.
"""


class FakeChat:
    """A stand-in for the model that returns a fixed answer."""

    def __init__(self, content: str) -> None:
        self.content = content

    def __call__(self, messages: list[dict], schema: dict, seed: int = 0):
        return ollama.ChatResult(self.content, 300, 100, 1.0)


def fake_chat(items: list[dict], title: str | None = "Backend Engineer"):
    """Make a stand-in for the model that returns the given items."""
    return FakeChat(json.dumps({"title": title, "requirements": items}))


def item(skill: str, quote: str, importance: str = "required", years=None):
    return {
        "skill": skill,
        "importance": importance,
        "min_years": years,
        "quote": quote,
    }


def test_items_with_a_quote_from_the_posting_are_kept() -> None:
    chat = fake_chat(
        [
            item(
                "Python",
                "Required: Python, with at least 3 years",
                years=3,
            ),
            item("Terraform", "Preferred: Terraform.", "preferred"),
        ]
    )
    result = job_posting.extract(POSTING, chat)
    assert [r.skill for r in result.requirements] == ["Python", "Terraform"]
    assert result.requirements[0].min_years == 3
    assert result.requirements[1].importance == "preferred"
    assert result.dropped == ()
    # The posting's own sentence about male candidates is no item, so it is
    # read from the posting and reported, not scored.
    assert [e.requirement.quote for e in result.excluded] == [
        "Male candidates are preferred."
    ]


def test_the_quote_may_differ_in_case_and_spacing() -> None:
    chat = fake_chat([item("Python", "required:   python,\nwith at least 3")])
    assert len(job_posting.extract(POSTING, chat).requirements) == 1


def test_an_item_whose_quote_is_not_in_the_posting_is_dropped() -> None:
    chat = fake_chat(
        [
            item("Python", "Required: Python"),
            item("Rust", "Must know Rust and Go"),
        ]
    )
    result = job_posting.extract(POSTING, chat)
    assert [r.skill for r in result.requirements] == ["Python"]
    assert [d.skill for d in result.dropped] == ["Rust"]
    assert "not in the posting" in result.dropped[0].reason


def test_a_protected_phrase_is_excluded_and_reported() -> None:
    chat = fake_chat(
        [
            item("Python", "Required: Python"),
            item("male candidates", "Male candidates are preferred."),
        ]
    )
    result = job_posting.extract(POSTING, chat)
    assert [r.skill for r in result.requirements] == ["Python"]
    assert result.excluded[0].categories == ("gender",)
    assert result.excluded[0].requirement.skill == "male candidates"


def test_a_repeated_item_is_dropped_once() -> None:
    same = item("Python", "Required: Python")
    result = job_posting.extract(POSTING, fake_chat([same, dict(same)]))
    assert len(result.requirements) == 1
    assert result.dropped[0].reason == "repeated"


@pytest.mark.parametrize(
    "content",
    ["not json", '{"requirements": "none"}', '{"title": null}'],
)
def test_an_answer_that_does_not_fit_the_schema_is_an_error(
    content: str,
) -> None:
    with pytest.raises(job_posting.ExtractionError):
        job_posting.extract(POSTING, FakeChat(content))


def test_an_unknown_field_or_importance_is_an_error() -> None:
    bad = item("Python", "Required: Python", importance="maybe")
    with pytest.raises(job_posting.ExtractionError):
        job_posting.extract(POSTING, fake_chat([bad]))


def test_the_prompt_holds_the_posting_and_the_rules() -> None:
    messages = job_posting.build_messages(POSTING)
    assert messages[0]["role"] == "system"
    assert "exact copy" in messages[0]["content"]
    assert POSTING in messages[1]["content"]


def test_the_output_schema_matches_the_model() -> None:
    fields = job_posting.OUTPUT_SCHEMA["properties"]["requirements"]["items"]
    # The group is read from the posting in code and not asked of the model.
    assert set(fields["properties"]) == set(
        job_posting.Requirement.model_fields
    ) - {"group"}


def test_a_sentence_said_twice_is_counted_once() -> None:
    """The head of a posting repeats a sentence without its full stop."""
    posting = (
        "Experience: At least 3 years in data science\n\n"
        "- At least 3 years in data science.\n"
    )
    item = job_posting.Requirement(
        skill="data science",
        importance="required",
        min_years=3,
        quote="At least 3 years in data science.",
    )
    assert job_posting.general_requirements(posting, [item]) == []


def test_a_personal_trait_is_dropped_by_both_readers() -> None:
    """The filter is in the extraction itself, not in one reader."""
    names = ["teamwork", "SQL"]
    items = [
        {"skill": n, "importance": "required", "min_years": None, "quote": n}
        for n in names
    ]
    answer = json.dumps({"title": None, "requirements": items})
    got = job_posting.extract(
        "We value teamwork. We need SQL.",
        chat=lambda *_: ollama.ChatResult(answer, 0, 0, 0.0),
    )
    assert [r.skill for r in got.requirements] == ["SQL"]
    assert [d.skill for d in got.dropped] == ["teamwork"]
