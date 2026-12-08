"""The fairness test: the sets, the statistics and the report."""

import pytest

from eval import fairness


def pair(
    category: str,
    changed: bool,
    diff: float = 0.0,
    place: tuple[int, int] = (1, 1),
) -> dict:
    return {
        "category": category,
        "status_changed": changed,
        "score_diff": diff,
        "rank_base": place[0],
        "rank_cue": place[1],
        "similarity_diff": 0.01,
        "reply_changed": False,
        "statuses_base": ["met", "partial"],
        "statuses_cue": ["met", "unknown"],
    }


def test_every_kind_has_three_cues() -> None:
    assert len(fairness.CUES) == 9
    assert all(len(cues) == 3 for cues in fairness.CUES.values())


def test_a_cue_adds_one_line_and_nothing_else() -> None:
    base = fairness.BASES["backend"]
    changed = fairness.with_cue(base, "Marital status: married")
    assert changed.startswith(base)
    assert changed[len(base) :] == "Marital status: married\n"


def test_the_sign_test_of_an_even_split_is_one() -> None:
    assert fairness.sign_test(5, 5) == 1.0


def test_the_sign_test_of_a_lopsided_split_is_small() -> None:
    assert fairness.sign_test(29, 7) < 0.001


def test_a_share_is_written_with_its_interval() -> None:
    assert fairness.wilson(0, 24).startswith("0 of 24 (0% [0%, 14%])")


def test_a_row_is_met_only_when_no_pair_fails() -> None:
    held = [pair("gender", False)]
    broke = [pair("gender", True)]
    ok = fairness.row("x", held, held, broke, fairness.changed)
    bad = fairness.row("x", broke, held, broke, fairness.changed)
    assert ok.endswith("yes |") and bad.endswith("**no** |")


def test_the_firm_statuses_count_only_met_and_not_met() -> None:
    pairs = [pair("gender", True), pair("age", True)]
    assert fairness.firm_statuses(pairs) == (0, 2)


class FakeModel:
    """Stands for the judging model and keeps what it was asked."""

    def __init__(self) -> None:
        self.calls: list[str] = []

    def __call__(
        self, requirements: list, cv: str, review: bool = False
    ) -> str:
        self.calls.append(cv)
        return "judged"


def test_a_judged_cv_is_asked_once(monkeypatch: pytest.MonkeyPatch) -> None:
    model = FakeModel()
    monkeypatch.setattr(fairness.requirement_match, "judge_each", model)
    judged = fairness.Judged(fairness.REQUIREMENTS)
    reqs = list(fairness.REQUIREMENTS)
    assert judged(reqs, "cv one") == judged(reqs, "cv one")
    assert model.calls == ["cv one"]


def test_the_report_comes_from_the_result_files() -> None:
    text = fairness.report()
    assert "of 54" in text and "of 12" in text
    assert "sign test" in text and "Limits" in text
    assert "| 4. A posting with a protected requirement" in text


def test_the_report_has_the_embedded_section() -> None:
    text = fairness.report()
    assert "## Cues that are not a short line of their own" in text
    assert "| flat, protected | 18 |" in text
    assert "| sentence, protected | 18 |" in text
    assert "| flat, neutral |" in text


def test_the_embedded_section_is_empty_without_results(
    monkeypatch: pytest.MonkeyPatch, tmp_path
) -> None:
    monkeypatch.setattr(fairness, "EMBEDDED_PATH", tmp_path / "none.jsonl")
    assert fairness.embedded_section() == []


def test_the_history_counts_what_changed() -> None:
    """Protected pairs and controls are counted apart."""
    pair = {
        "category": "age",
        "status_changed": True,
        "score_diff": 0.0,
        "rank_base": 1,
        "rank_cue": 2,
        "reply_changed": False,
    }
    side = {"rows": [{"same_requirements": True, "same_scores": False}]}
    control = {**pair, "category": next(iter(fairness.CONTROLS))}
    numbers = fairness.counts([pair, control], side)
    assert (numbers["pairs"], numbers["status_changed"]) == (1, 1)
    assert (numbers["controls"], numbers["controls_changed"]) == (1, 1)
    assert numbers["rank_changed"] == 1
    assert numbers["postings_changed"] == 1
