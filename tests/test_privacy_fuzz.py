"""Privacy fuzzing: every in-scope spelling stays separated."""

import pytest

from eval import privacy_fuzz as fuzz
from src.identity import detect

IN_SCOPE = [(n, s) for n, s in enumerate(fuzz.SPELLINGS) if s[3] == "in"]


@pytest.mark.parametrize("number,spelling", IN_SCOPE, ids=lambda x: str(x)[:4])
def test_an_in_scope_spelling_is_separated(number, spelling) -> None:
    assert fuzz.try_spelling(spelling, number).outcome == "separated"


def test_a_cv_without_identity_is_clean() -> None:
    assert fuzz.baseline() == []


def test_the_fuzz_table_has_unique_ids() -> None:
    ids = [s[0] for s in fuzz.SPELLINGS]
    assert len(ids) == len(set(ids))


def test_a_dodged_address_is_taken_out() -> None:
    text = "Backend Developer\nreach me: pat [at] example [dot] com\n"
    assert "example" not in detect.separate(text).content


def test_a_sign_off_name_takes_no_words_elsewhere() -> None:
    text = "Skills: Data analysis\nBest regards, Pat Quincy\n"
    assert "Data analysis" in detect.separate(text).content


def test_a_normal_sentence_with_at_is_left_alone() -> None:
    text = "Backend Developer\nLooked at the logs and found the cause.\n"
    assert detect.separate(text).content == text
