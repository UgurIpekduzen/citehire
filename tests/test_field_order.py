"""Tests for the field-order measure (no model)."""

from eval import field_order
from src.knowledge import ollama, requirement_match


def test_schema_order():
    """The quote-first schema lists the quote before the status."""
    first = field_order.ordered_schema("status_first")
    second = field_order.ordered_schema("quote_first")
    assert list(first["properties"]) == ["status", "quote"]
    assert list(second["properties"]) == ["quote", "status"]
    assert second["required"] == ["quote", "status"]


def test_application_schema_unchanged():
    """The wrapper never touches the schema of the application."""
    field_order.ordered_schema("quote_first")
    assert list(requirement_match.EACH_SCHEMA["properties"]) == [
        "status",
        "quote",
    ]


def test_read_a_raw_answer():
    """A raw answer is described before any check."""
    messages = [
        {"role": "system", "content": "rules"},
        {
            "role": "user",
            "content": "Requirement:\n1. X\n\nCV:\nKnows Python well.\n\n"
            "Give one judgement for this requirement.",
        },
    ]
    answer = ollama.ChatResult(
        '{"quote": "Knows Python", "status": "met"}', 10, 7, 0.5
    )
    seen = field_order.Recorder.read(messages, answer)
    assert seen["first"] == ["quote"]
    assert seen["in_cv"] and seen["quoted"]
    assert field_order.raw_summary([seen])["no_quote"] == 0


def test_differing_cells():
    """Cells with other statuses are counted with their move."""
    one = {"a": ["met", "met"], "b": ["unknown", "unknown"]}
    two = {"a": ["met", "met"], "b": ["met", "met"]}
    count, total, moved = field_order.differing(one, two)
    assert (count, total) == (1, 2)
    assert moved[("unknown", "met")] == 1
