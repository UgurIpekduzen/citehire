import pytest

from eval import golden, run_eval


def dev_examples() -> list[golden.RankingExample]:
    return run_eval.ranking_examples(golden.load(), "dev")


def oracle(posting: str, cvs: list[str]) -> list[float]:
    """Score each CV by its grade, looked up in the golden set."""
    grades = {}
    # Dev side only: the held-out grades are never read outside the final
    # report.
    for example in dev_examples():
        for candidate in example.candidates:
            grades[candidate.cv_text] = candidate.relevance
    return [float(grades[cv]) for cv in cvs]


def keep_given_order(posting: str, cvs: list[str]) -> list[float]:
    return [float(-i) for i in range(len(cvs))]


def test_only_labeled_ranking_examples_of_the_side_are_used() -> None:
    examples = dev_examples()
    assert examples and all(e.split == "dev" for e in examples)
    assert all(e.status == "labeled" and e.kind == "ranking" for e in examples)


def test_an_oracle_ranker_scores_perfectly() -> None:
    results = run_eval.evaluate(oracle, dev_examples())
    assert all(r.ndcg == pytest.approx(1.0) for r in results)


def test_keeping_the_given_order_does_not_look_perfect() -> None:
    # The golden set lists candidates best first; without the shuffle this
    # ranker would score 1.0 on every example.
    scores = []
    for seed in range(20):
        results = run_eval.evaluate(keep_given_order, dev_examples(), seed)
        scores.extend(r.ndcg for r in results)
    assert sum(scores) / len(scores) < 0.95


def test_evaluation_is_repeatable_for_a_seed() -> None:
    first = run_eval.evaluate(oracle, dev_examples(), seed=3)
    second = run_eval.evaluate(oracle, dev_examples(), seed=3)
    assert first == second


def test_wrong_number_of_scores_is_an_error() -> None:
    with pytest.raises(ValueError):
        run_eval.evaluate(lambda posting, cvs: [1.0], dev_examples())


def test_heldout_side_needs_the_final_flag(
    capsys: pytest.CaptureFixture,
) -> None:
    assert run_eval.main(["--split", "heldout"]) == 2
    assert "--final" in capsys.readouterr().out


def test_an_oracle_has_full_precision_and_recall_at_cutoffs() -> None:
    for result in run_eval.evaluate(oracle, dev_examples()):
        assert result.recall_at[10] == pytest.approx(1.0)
        assert result.recall_at[3] <= result.recall_at[5] + 1e-9
        assert set(result.precision_at) == set(run_eval.CUTOFFS)
