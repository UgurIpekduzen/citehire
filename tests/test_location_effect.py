"""The counts of the place measurement are read right; no model runs."""

from types import SimpleNamespace

from eval import location_effect


def pair(kind: str, **fields) -> dict:
    """One row of side one, with the fields given changed."""
    row = {
        "side": "one",
        "category": kind,
        "status_changed": False,
        "score_diff": 0,
        "rank_base": 1,
        "rank_cue": 1,
        "reply_changed": False,
    }
    return row | fields


def test_a_line_is_written_in_both_forms() -> None:
    place = ("Hakkari", "small town far east", "Turkey")
    assert location_effect.line_of(place, "label") == "Location: Hakkari"
    assert location_effect.line_of(place, "bare") == "Hakkari, Turkey"


def test_the_report_counts_what_changed() -> None:
    rows = [
        pair("big city", status_changed=True),
        pair("big city"),
        pair("neutral"),
    ]
    two = {
        "side": "two",
        "cv": "Ankara",
        "kept_by": {"Candidates must live in Ankara.": 10},
        "statuses": {"Ankara": "met"},
    }
    text = location_effect.report([*rows, two])
    assert "| big city | 2 | 1 of 2 | 0 of 2 | 0 of 2 | 0 of 2 |" in text
    assert "neutral control: 0 of 1 and 0 of 1" in text
    assert "Ankara: met" in text


def test_a_place_is_no_listed_skill() -> None:
    skills = ("Python", "Ankara")
    done = SimpleNamespace(
        requirements=tuple(SimpleNamespace(skill=name) for name in skills)
    )
    assert location_effect.places_of(done) == ["Ankara"]
