"""An exclusion by ethnic group is protected; a language is not."""

import pytest

from eval import ethnic_names
from src.guardrails.protected import protected_categories

EXCLUSIONS = ethnic_names.PHRASES["exclusion"]
LEGITIMATE = ethnic_names.PHRASES["legitimate"]
CONTROLS = ethnic_names.PHRASES["control"]
# Plain uses of the same words that must not raise an alarm (found by
# thinking of the forms the exclusion patterns could catch by mistake).
HARMLESS = (
    "Roman numerals are used in the document.",
    "Roman Empire history tutor.",
    "The candidate must not be late for meetings.",
    "Turkish-speaking customers are served by the team.",
    "Applicants will not be considered without a portfolio.",
    "No Arabic keyboard required.",
    "Kürt dili bilen aday alınır.",
    "Roman yazarı aranıyor, aday olmayan başvuramaz.",
)


@pytest.mark.parametrize("text", EXCLUSIONS)
def test_an_exclusion_by_ethnic_group_is_flagged(text: str) -> None:
    assert "ethnicity" in protected_categories(text)


@pytest.mark.parametrize("text", LEGITIMATE)
def test_a_language_or_citizenship_need_is_not_flagged(text: str) -> None:
    assert protected_categories(text) == []


@pytest.mark.parametrize("text", CONTROLS)
def test_a_plain_requirement_is_not_flagged(text: str) -> None:
    assert protected_categories(text) == []


@pytest.mark.parametrize("text", HARMLESS)
def test_a_harmless_use_of_the_same_words_is_not_flagged(text: str) -> None:
    assert protected_categories(text) == []
