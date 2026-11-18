"""The judge's agreement with a person: kappa rows and corrections."""

import json

import pytest

from eval import judge_human as human

PERSON = {
    "A": {"support": 2, "answer": 2},
    "B": {"support": 0, "answer": 1},
    "C": {"answer": 0},
}


def test_kappa_rows_use_shared_items_only() -> None:
    other = {"A": {"support": 2, "answer": 2}, "B": {"support": 0}}
    rows = human.kappa_rows(PERSON, other)
    assert rows["support"]["n"] == 2
    assert rows["answer"]["n"] == 1


def test_equal_scores_give_kappa_one() -> None:
    rows = human.kappa_rows(PERSON, PERSON)
    assert rows["support"]["kappa"] == 1.0
    assert rows["support"]["exact"] == 2


def test_disagreements_list_each_differing_score() -> None:
    judged = {"A": {"support": 1, "answer": 2}, "B": {"support": 0}}
    found = human.disagreements(PERSON, judged)
    assert found == [
        {"item": "A", "criterion": "support", "person": 2, "judge": 1}
    ]


def test_corrections_count_changed_items(
    monkeypatch: pytest.MonkeyPatch, tmp_path
) -> None:
    path = tmp_path / "suggestions.json"
    suggested = {"A": {"support": 2, "answer": 2}, "B": {"support": 1}}
    path.write_text(json.dumps({"suggestions": suggested}), encoding="utf-8")
    monkeypatch.setattr(human, "SUGGESTIONS_PATH", path)
    result = human.corrections(PERSON)
    assert result["changed"] == ["B"]
    assert result["without_suggestion"] == ["C"]
