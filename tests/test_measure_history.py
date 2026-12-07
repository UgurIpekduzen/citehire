"""Tests for the history of extraction measurements."""

from datetime import UTC, datetime
from pathlib import Path

from eval import measure_history as mh
from eval.run_extraction import Outcome


def outcome(pid: str, expected: int, predicted: int, matched: int) -> Outcome:
    """Return an outcome with the right importance and years everywhere."""
    return Outcome(
        pid, expected, predicted, matched, matched, matched, 0, 0, 0, 2.0
    )


def record(set_name: str, precision: float, recall: float, groups=()):
    """Return a record with the numbers given."""
    return mh.Record(
        "2026-12-07T10:00:00+00:00",
        set_name,
        "abc1234",
        2,
        1,
        precision,
        recall,
        1.0,
        1.0,
        2.0,
        list(groups),
    )


def test_summary_counts_over_every_outcome() -> None:
    """Precision and recall are sums over the outcomes, not a mean."""
    named = [("a", outcome("p1", 10, 8, 8)), ("b", outcome("p2", 10, 12, 10))]
    now = datetime(2026, 12, 7, 9, 30, tzinfo=UTC)
    made = mh.summarize("dev", named, 3, commit="abc", now=now)
    assert made.precision == 18 / 20
    assert made.recall == 18 / 20
    assert made.postings == 2
    assert made.when == "2026-12-07T09:30:00+00:00"
    assert [g.name for g in made.groups] == ["a", "b"]


def test_append_and_load_round_trip(tmp_path: Path) -> None:
    """A record written is read back equal, with its groups."""
    path = tmp_path / "data" / "h.jsonl"
    first = record("dev", 0.9, 0.8, [mh.Group("a", 3, 0.9, 0.8)])
    mh.append(first, path)
    mh.append(record("real", 0.7, 0.6), path)
    assert mh.load(path)[0] == first
    assert mh.sets(mh.load(path)) == ["dev", "real"]


def test_load_skips_a_cut_line(tmp_path: Path) -> None:
    """A run stopped while writing must not hide the lines before it."""
    path = tmp_path / "h.jsonl"
    mh.append(record("dev", 0.9, 0.8), path)
    with path.open("a", encoding="utf-8") as out:
        out.write('{"when": "2026-12-0')
    assert len(mh.load(path)) == 1


def test_load_of_a_missing_file_is_empty(tmp_path: Path) -> None:
    """No history yet is an empty list, not an error."""
    assert mh.load(tmp_path / "none.jsonl") == []


def test_a_small_move_is_a_spread() -> None:
    """A move under the noise is not called up or down."""
    assert mh.change(0.90, 0.91) == "spread"
    assert mh.change(0.90, 0.90) == "same"
    assert mh.change(0.90, 0.95) == "up"
    assert mh.change(0.90, 0.80) == "down"


def test_last_two_picks_the_runs_of_one_set() -> None:
    """The run before the last is taken from the same set only."""
    rows = [record("dev", 0.5, 0.5), record("real", 0.6, 0.6)]
    rows += [record("dev", 0.7, 0.7)]
    before, after = mh.last_two(rows, "dev")
    assert (before.precision, after.precision) == (0.5, 0.7)
    assert mh.last_two(rows, "real")[0] is None
    assert mh.last_two(rows, "none") == (None, None)


def test_compare_names_a_group_that_moved() -> None:
    """A group is named only when it moved more than the spread."""
    old = record(
        "trends",
        0.9,
        0.9,
        [mh.Group("faq", 6, 0.9, 0.9), mh.Group("story", 6, 0.9, 0.9)],
    )
    new = record(
        "trends",
        0.9,
        0.9,
        [mh.Group("faq", 6, 0.9, 0.7), mh.Group("story", 6, 0.91, 0.9)],
    )
    text = "\n".join(mh.compare(old, new))
    assert "faq recall 0.900 to 0.700" in text
    assert "story" not in text
