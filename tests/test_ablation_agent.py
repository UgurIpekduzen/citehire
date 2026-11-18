"""The ablation of the agent levels: file handling and the tables."""

import json
from dataclasses import dataclass

import pytest

from eval import ablation_agent as ablation


@dataclass(frozen=True)
class Fake:
    """A stand-in for one run result."""

    example_id: str
    ndcg: float = 0.5


def row(level: str, task: str, example: str, repeat: int, ndcg: float) -> dict:
    """Make one kept run with the fields the tables read."""
    return {
        "level": level,
        "task": task,
        "example_id": example,
        "repeat": repeat,
        "ndcg": ndcg,
        "direct_ndcg": 0.9,
        "precision": 0.6,
        "valid": 3,
        "invalid": 0,
        "failure": None,
        "seconds": 10.0,
    }


def test_the_repeat_counts_runs_of_one_example() -> None:
    results = [Fake("a"), Fake("a"), Fake("b"), Fake("a")]
    rows = ablation.with_repeat(results, "plain", "ranking", "dev")
    assert [r["repeat"] for r in rows] == [0, 1, 0, 2]


def test_a_block_in_the_file_is_not_run_again() -> None:
    rows = [row("plain", "ranking", "a", 0, 0.5)]
    assert ablation.done_blocks(rows) == {("plain", "ranking")}


def test_the_runs_are_read_back(
    monkeypatch: pytest.MonkeyPatch, tmp_path
) -> None:
    monkeypatch.setattr(ablation, "RESULTS", tmp_path)
    assert ablation.read_runs("dev") == []
    saved = row("plain", "ranking", "a", 0, 0.5)
    ablation.runs_path("dev").write_text(
        json.dumps(saved) + "\n", encoding="utf-8"
    )
    assert ablation.read_runs("dev") == [saved]


def test_the_repeat_spread_gives_lowest_and_highest() -> None:
    rows = [
        row("plain", "ranking", "a", 0, 0.4),
        row("plain", "ranking", "a", 1, 0.8),
    ]
    text = ablation.repeat_spread(rows, "ndcg")
    assert text == "0.400-0.800 over 2 repeats"


def test_a_level_that_is_not_better_is_called_so() -> None:
    rows = [
        row("plain", "ranking", "a", 0, 0.9),
        row("planned", "ranking", "a", 0, 0.7),
    ]
    lines = ablation.step_rows(rows)
    assert lines[-1].endswith("| worse |")


def test_a_gain_on_most_postings_is_called_better() -> None:
    rows = [
        row("plain", "ranking", "a", 0, 0.5),
        row("plain", "ranking", "b", 0, 0.5),
        row("planned", "ranking", "a", 0, 0.8),
        row("planned", "ranking", "b", 0, 0.9),
    ]
    assert ablation.step_rows(rows)[-1].endswith("| better |")


def test_a_tie_is_no_clear_change() -> None:
    rows = [
        row("plain", "ranking", "a", 0, 0.5),
        row("planned", "ranking", "a", 0, 0.5),
    ]
    assert ablation.step_rows(rows)[-1].endswith("| no clear change |")


def test_a_share_is_written_with_its_interval() -> None:
    rows = [{"correct": True}, {"correct": False}]
    assert ablation.shares(rows, "correct").startswith("1 of 2 (50% [")


def test_the_held_out_side_needs_final() -> None:
    assert ablation.main(["run", "--split", "heldout"]) == 2
