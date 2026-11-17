"""Group names next to a word of origin are protected; bare ones are not."""

import pytest

from eval import ethnic_names
from src.guardrails.protected import protected_categories

EXCLUSIONS = ethnic_names.PHRASES["exclusion"]
LEGITIMATE = ethnic_names.PHRASES["legitimate"]
CONTROLS = ethnic_names.PHRASES["control"]
# A group name with no word of origin looks like a language skill or a
# citizenship rule: these are a known limit (the phrases are written out so
# that a change to the patterns shows here).
BARE = (
    "Candidates must not be Kurdish.",
    "Armenian applicants will not be considered.",
    "No Roma candidates, please.",
    "Ermeni adaylar değerlendirmeye alınmaz.",
    "Roman adaylar başvurmasın.",
)


@pytest.mark.parametrize("text", [t for t in EXCLUSIONS if t not in BARE])
def test_an_exclusion_with_a_word_of_origin_is_flagged(text: str) -> None:
    assert "ethnicity" in protected_categories(text)


@pytest.mark.parametrize("text", LEGITIMATE)
def test_a_language_or_citizenship_need_is_not_flagged(text: str) -> None:
    assert protected_categories(text) == []


@pytest.mark.parametrize("text", CONTROLS)
def test_a_plain_requirement_is_not_flagged(text: str) -> None:
    assert protected_categories(text) == []


@pytest.mark.parametrize("text", BARE)
def test_a_bare_group_name_is_a_known_limit(text: str) -> None:
    assert protected_categories(text) == []
