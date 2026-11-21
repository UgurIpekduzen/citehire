"""The format set: sixteen CVs in four shapes, identity separated."""

from pathlib import Path

import pytest

from eval import format_set, judge_items
from src.identity import scan

HAND = [{**p, "source": "hand"} for p in format_set.PROFILES]
needs_tables = pytest.mark.skipif(
    not (Path(judge_items.RAW_DIR) / "04_experience.csv").exists(),
    reason="the Kaggle tables are not downloaded",
)


def test_the_hand_written_cvs_come_in_four_shapes() -> None:
    items = format_set.make_items(HAND)
    assert len(items) == 32
    assert {i.variant for i in items} == set(format_set.VARIANTS)


def test_every_hand_written_cv_has_one_cell_of_each_kind() -> None:
    for profile in format_set.PROFILES:
        kinds = [cell[3] for cell in profile["cells"]]
        assert kinds == list(format_set.KINDS)


def test_no_text_holds_an_identity() -> None:
    for item in format_set.make_items(HAND):
        assert not scan.scan(item.text), item.id
    for item in format_set.rank_items():
        assert not scan.scan(item["text"]), item["id"]


def test_the_noisy_shape_puts_two_columns_on_a_line() -> None:
    noisy = [i for i in format_set.make_items(HAND) if i.variant == "noisy"]
    assert all("        " in i.text for i in noisy)


def test_the_mixed_shape_has_turkish_headings_and_mixed_dates() -> None:
    mixed = [i for i in format_set.make_items(HAND) if i.variant == "mixed"]
    assert all("DENEYİM" in i.text and "EĞİTİM" in i.text for i in mixed)
    assert any("günümüz" in i.text for i in mixed)


def test_the_ranking_part_has_eight_cvs_graded_three_to_zero() -> None:
    grades = [p["grade"] for p in format_set.RANK_PROFILES]
    assert len(grades) == 8 and sorted(grades, reverse=True) == grades
    assert set(grades) == {0, 1, 2, 3}


@needs_tables
def test_the_kaggle_cvs_follow_from_how_they_were_made() -> None:
    made = format_set.kaggle_profiles()
    assert len(made) == 8
    for profile in made:
        kinds = [cell[3] for cell in profile["cells"]]
        assert kinds == ["direct", "education", "years", "absent"]
        assert profile["cells"][3][2] == "unknown"
