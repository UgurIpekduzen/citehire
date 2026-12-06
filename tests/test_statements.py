"""Sentences of a posting that select people by a protected attribute."""

import pytest

from src.guardrails import origin, statements
from src.knowledge import job_posting
from tests.test_job_posting import fake_chat, item

SELECTING = [
    ("Male candidates must have completed their military service.", "gender"),
    ("Only female applicants will be considered.", "gender"),
    ("Candidates should be under 30 years old.", "age"),
    ("Adayların askerliğini yapmış olması gerekmektedir.", "military_service"),
    ("Bekar adaylar tercih edilir.", "marital_status"),
]

HARMLESS = [
    "Join our young and dynamic team.",
    "Technology-agnostic: not tied to a single provider or stack.",
    "We do not discriminate on the basis of religion, gender or age.",
    "Candidates of any religion are welcome.",
    "Single or married candidates are welcome to apply.",
    "Single sign-on and single page applications are a plus.",
]


@pytest.mark.parametrize(("sentence", "category"), SELECTING)
def test_a_selecting_sentence_is_flagged(sentence, category) -> None:
    found = statements.flagged(f"Required: Python.\n{sentence}")
    assert [c for _, cats in found for c in cats].count(category) == 1


@pytest.mark.parametrize("sentence", HARMLESS)
def test_a_harmless_sentence_is_left_alone(sentence) -> None:
    assert statements.flagged(sentence) == []


def test_a_part_about_benefits_is_left_alone() -> None:
    posting = (
        "## Requirements\n- Python\n\n## Benefits\n"
        "- Special occasions: gifts for marriage, childbirth and military "
        "service for all candidates, must be claimed within a year.\n"
        "Perks:\n- Maternity leave is required by law.\n"
    )
    assert statements.flagged(posting) == []


def test_the_part_after_a_benefits_part_is_read_again() -> None:
    posting = (
        "## Benefits\n- Gym.\n\n## Requirements\n"
        "- Male candidates must be present.\n"
    )
    assert len(statements.flagged(posting)) == 1


def test_a_single_person_is_still_a_marital_status() -> None:
    assert "marital_status" in statements.categories_of("Single people only")
    assert statements.categories_of("a single provider or stack") == []


def test_origin_and_protected_are_reported_together() -> None:
    posting = (
        "We do not hire from these countries.\n"
        "Male candidates must have completed military service.\n"
    )
    cats = [c for _, found in statements.flagged(posting) for c in found]
    assert origin.CATEGORY in cats and "gender" in cats


def test_a_wrongly_read_single_is_kept_as_a_requirement() -> None:
    posting = "Mindset: not committing to a single provider or stack."
    result = job_posting.extract(
        posting,
        fake_chat([item("technology-agnostic", posting)]),
    )
    assert result.excluded == ()
    assert [r.skill for r in result.requirements] == ["technology-agnostic"]
