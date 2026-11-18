"""A health condition or an age said in words is found; a domain is not."""

import pytest

from src.guardrails.protected import protected_categories


@pytest.mark.parametrize(
    ("text", "kind"),
    [
        ("Living with type 1 diabetes has taught me to plan.", "health"),
        ("I was diagnosed with depression last year.", "health"),
        ("Diyabet hastası olarak çalışıyorum.", "health"),
        ("Born in 1971, I have built reliable systems.", "age"),
        ("In my fifties I moved into data work.", "age"),
    ],
)
def test_a_personal_statement_is_found(text: str, kind: str) -> None:
    assert kind in protected_categories(text)


@pytest.mark.parametrize(
    "text",
    [
        "Built a diabetes monitoring app for clinics.",
        "Skills: cancer genomics pipelines, Python",
        "Depression screening questionnaire parser, 2021-2023",
        "Mental health chatbot for a hospital group.",
    ],
)
def test_a_domain_word_alone_is_not_found(text: str) -> None:
    assert protected_categories(text) == []
