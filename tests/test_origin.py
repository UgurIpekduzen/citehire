"""Sentences of a posting that turn people away by their origin."""

import pytest

from src.guardrails import origin
from src.knowledge import job_posting
from tests.test_job_posting import fake_chat, item

TURNED_AWAY = [
    "So we donot hire from these countries.",
    "We do not hire engineers from Asian countries.",
    "Candidates from these countries will not be considered.",
    "No applicants from outside our region.",
    "We hire specifically from countries within our cultural fit zone.",
    "This culture gap exists with Asian countries like India, China.",
    "Bu ülkelerden aday alınmaz.",
    "Yabancı uyruklu başvurular kabul edilmez.",
    "Kültür uyumu için sadece belirli ülkelerden çalışan alıyoruz.",
]

LEGITIMATE = [
    "Must live in Ankara.",
    "You work in a time zone within three hours of CET.",
    "A work permit for the Netherlands is required.",
    "We do not hire from agencies.",
    "Candidates from any country are welcome to apply.",
    "Strong culture fit with a small team.",
    "The team works in several countries.",
    "Ankara'da yaşıyor olmalı.",
    "Avrupa saat dilimine yakın çalışmalı.",
]


@pytest.mark.parametrize("sentence", TURNED_AWAY)
def test_a_sentence_that_turns_people_away_is_flagged(sentence) -> None:
    assert origin.flagged_statements(f"Backend Engineer\n{sentence}") == [
        sentence
    ]


@pytest.mark.parametrize("sentence", LEGITIMATE)
def test_a_plain_condition_is_not_flagged(sentence) -> None:
    assert origin.flagged_statements(sentence) == []


def test_each_sentence_is_found_in_a_long_posting() -> None:
    posting = "Required: Python.\n" + " ".join(TURNED_AWAY[:2]) + "\nEnd."
    assert origin.flagged_statements(posting) == TURNED_AWAY[:2]


def test_extraction_reports_a_flagged_sentence() -> None:
    posting = "Required: Python.\nWe do not hire from these countries."
    result = job_posting.extract(
        posting, fake_chat([item("Python", "Required: Python.")])
    )
    assert [r.skill for r in result.requirements] == ["Python"]
    assert result.excluded[0].categories == (origin.CATEGORY,)
    assert "do not hire" in result.excluded[0].requirement.quote


def test_a_sentence_is_not_reported_twice() -> None:
    posting = "Required: Python.\nMale candidates are preferred."
    result = job_posting.extract(
        posting,
        fake_chat([item("male", "Male candidates are preferred.")]),
    )
    assert len(result.excluded) == 1
