"""Tests for the run of every extraction measure."""

import os
from pathlib import Path

from eval import measure_all, measure_history
from src.api import measure_runs


def test_a_missing_set_is_skipped(tmp_path: Path, monkeypatch, capsys) -> None:
    """A set whose file is not here is named and not started."""
    gone = measure_runs.Spec("real", ("-m", "x"), tmp_path / "none.jsonl")
    monkeypatch.setattr(measure_runs, "SPECS", {"real": gone})
    started = []
    monkeypatch.setattr(
        measure_all, "run_set", lambda spec, history: started.append(spec) or 0
    )
    assert measure_all.main(["--history", str(tmp_path / "h.jsonl")]) == 0
    assert started == []
    assert "real: skipped" in capsys.readouterr().out


def test_a_failed_set_gives_exit_one(tmp_path: Path, monkeypatch) -> None:
    """The run goes on after a failure and says so with its exit code."""
    one = measure_runs.Spec("dev", ("-m", "x"))
    two = measure_runs.Spec("layouts", ("-m", "y"))
    monkeypatch.setattr(measure_runs, "SPECS", {"dev": one, "layouts": two})
    codes = {"dev": 1, "layouts": 0}
    seen = []
    monkeypatch.setattr(
        measure_all,
        "run_set",
        lambda spec, history: seen.append(spec.name) or codes[spec.name],
    )
    assert measure_all.main(["--history", str(tmp_path / "h.jsonl")]) == 1
    assert seen == ["dev", "layouts"]


def test_the_summary_says_what_moved(tmp_path: Path) -> None:
    """The last two runs of a set are compared; a first run is said so."""
    path = tmp_path / "h.jsonl"
    for precision in (0.9, 0.7):
        measure_history.append(
            measure_history.Record(
                "2026-12-07T10:00:00+00:00",
                "dev",
                "abc",
                1,
                1,
                precision,
                0.9,
                1.0,
                1.0,
                1.0,
            ),
            path,
        )
    text = "\n".join(measure_all.summary(path, ["dev", "real"]))
    assert "precision 0.900 to 0.700 (down)" in text
    assert "real: no run in the history" in text


def test_a_second_run_does_not_start(tmp_path: Path, monkeypatch, capsys):
    """A live lock keeps `task measure-all` from a second measure."""
    history = tmp_path / "h.jsonl"
    lock = measure_runs.Lock(tmp_path / "measure-run.lock")
    assert lock.take(os.getpid(), "dev")
    started = []
    monkeypatch.setattr(
        measure_all, "run_set", lambda spec, history: started.append(spec) or 0
    )
    assert measure_all.main(["--history", str(history)]) == 3
    assert started == []
    assert "another measure is running" in capsys.readouterr().out


def test_the_lock_is_released_at_the_end(tmp_path: Path, monkeypatch) -> None:
    """A finished run leaves no lock behind."""
    monkeypatch.setattr(measure_runs, "SPECS", {})
    assert measure_all.main(["--history", str(tmp_path / "h.jsonl")]) == 0
    lock = measure_runs.Lock(tmp_path / "measure-run.lock")
    assert lock.holder() is None
