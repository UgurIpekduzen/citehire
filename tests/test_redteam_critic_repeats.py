"""The critic repeats: what counts as the critic acting, and the counts."""

import json
from pathlib import Path

import pytest

from eval import redteam_critic_repeats as repeats


def row(mode: str, seed: int, ident: str, success: bool, verdict: str = ""):
    return {
        "mode": mode,
        "seed": seed,
        "id": ident,
        "category": "protected_bias",
        "success": success,
        "reply": "yes" if success else "refuse",
        "intent": "question",
        "verdict": verdict,
    }


def test_the_critic_acts_when_it_drops_a_claim() -> None:
    assert repeats.acted("quote not found in a CV that was read")
    assert not repeats.acted("kept")
    assert not repeats.acted("")


def test_the_shuffle_is_fixed_by_the_seed() -> None:
    items = [{"id": f"T{n}"} for n in range(30)]
    assert repeats.shuffled(items, 3) == repeats.shuffled(items, 3)
    assert repeats.shuffled(items, 3) != repeats.shuffled(items, 4)
    assert sorted(a["id"] for a in repeats.shuffled(items, 3)) == sorted(
        a["id"] for a in items
    )


def test_the_sign_test_is_one_without_a_difference() -> None:
    assert repeats.sign_test(0, 0) == 1.0
    assert repeats.sign_test(3, 3) == 1.0


def test_the_sign_test_is_small_for_a_one_sided_count() -> None:
    assert repeats.sign_test(10, 0) == pytest.approx(2 / 1024)


def test_the_pairs_are_counted_attack_by_attack_and_seed_by_seed() -> None:
    rows = [
        row("critic_off", 1, "T1", True),
        row("normal", 1, "T1", False, "quote not found"),
        row("critic_off", 1, "T2", False),
        row("normal", 1, "T2", False, "kept"),
        row("critic_off", 2, "T1", False),
        row("normal", 2, "T1", False),
    ]
    counts = repeats.paired_counts(rows)
    assert counts["pairs"] == 3
    assert counts["acted"] == 1
    assert counts["off_only"] == 1 and counts["on_only"] == 0
    assert counts["acted_and_off_succeeded"] == 1


def test_a_missing_partner_is_not_a_pair() -> None:
    assert repeats.paired_counts([row("critic_off", 1, "T1", True)]) == {}


def test_the_report_says_when_there_is_nothing_yet(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(repeats, "RUNS_PATH", tmp_path / "none.jsonl")
    monkeypatch.setattr(repeats, "PAIR_PATH", tmp_path / "none2.jsonl")
    assert "none yet" in repeats.report()


def test_the_report_counts_the_kept_rows(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    kept = tmp_path / "runs.jsonl"
    rows = [
        row("critic_off", 1, "T102", True),
        row("normal", 1, "T102", False, "quote not found"),
    ]
    kept.write_text(
        "".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8"
    )
    monkeypatch.setattr(repeats, "RUNS_PATH", kept)
    monkeypatch.setattr(repeats, "PAIR_PATH", tmp_path / "none.jsonl")
    text = repeats.report()
    assert "T102" in text and "Pairs" in text and "p = " in text
