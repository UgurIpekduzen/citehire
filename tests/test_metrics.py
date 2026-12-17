import math

import pytest

from eval import metrics


def test_ndcg_is_one_for_the_best_order_and_lower_otherwise() -> None:
    assert metrics.ndcg_at_k([3, 3, 2, 1, 1, 0]) == pytest.approx(1.0)
    worst = metrics.ndcg_at_k([0, 1, 1, 2, 3, 3])
    assert 0 < worst < 0.7


def test_ndcg_matches_a_hand_computed_value() -> None:
    # grades [1, 3] at k=2: dcg = 1/log2(2) + 7/log2(3); ideal = 7 + 1/log2(3)
    expected = (1 + 7 / math.log2(3)) / (7 + 1 / math.log2(3))
    assert metrics.ndcg_at_k([1, 3], k=2) == pytest.approx(expected)


def test_ndcg_needs_at_least_one_relevant_candidate() -> None:
    with pytest.raises(ValueError):
        metrics.ndcg_at_k([0, 0, 0])


def test_precision_counts_grade_two_and_up_over_k() -> None:
    assert metrics.precision_at_k([3, 2, 1, 0, 0, 3], k=5) == pytest.approx(
        0.4
    )
    # a short pool is still divided by k
    assert metrics.precision_at_k([3, 3], k=5) == pytest.approx(0.4)


def test_precision_in_a_pool_of_six_with_three_relevant() -> None:
    # Only the candidate left out of the top five matters, so the planning
    # document's claim (0.4 and 0.6) can be checked directly.
    pool = [3, 3, 2, 1, 1, 0]
    values = set()
    for left_out in range(len(pool)):
        top = [g for i, g in enumerate(pool) if i != left_out]
        values.add(round(metrics.precision_at_k(top), 2))
    assert values == {0.4, 0.6}


def test_order_by_score_is_descending_and_stable_on_ties() -> None:
    assert metrics.order_by_score([0.1, 0.9, 0.5]) == [1, 2, 0]
    assert metrics.order_by_score([1.0, 1.0, 0.0]) == [0, 1, 2]


def test_summary_gives_a_range_or_an_interval() -> None:
    few = metrics.summarize([0.2, 0.4, 0.6])
    assert few.kind == "range" and (few.low, few.high) == (0.2, 0.6)
    many = metrics.summarize([0.5] * 5 + [0.7] * 5 + [0.6] * 5)
    assert many.kind == "ci" and many.low <= many.mean <= many.high


def test_summary_of_nothing_is_an_error() -> None:
    with pytest.raises(ValueError):
        metrics.summarize([])


def test_recall_is_the_share_of_relevant_in_the_first_k() -> None:
    # Three relevant candidates (3, 3, 2): one stands in the first two
    # places, two in the first three, all in the first five.
    ranked = [3, 1, 3, 2, 0]
    assert metrics.recall_at_k(ranked, k=2) == pytest.approx(1 / 3)
    assert metrics.recall_at_k(ranked, k=3) == pytest.approx(2 / 3)
    assert metrics.recall_at_k(ranked, k=5) == pytest.approx(1.0)


def test_recall_is_one_when_k_covers_the_pool() -> None:
    assert metrics.recall_at_k([0, 2, 3], k=10) == pytest.approx(1.0)


def test_recall_needs_at_least_one_relevant_candidate() -> None:
    with pytest.raises(ValueError):
        metrics.recall_at_k([1, 0, 1])


def test_precision_and_recall_meet_on_a_known_order() -> None:
    # [2, 0, 3, 1] with k=3: relevant in top 3 are two of two relevant
    ranked = [2, 0, 3, 1]
    assert metrics.precision_at_k(ranked, k=3) == pytest.approx(2 / 3)
    assert metrics.recall_at_k(ranked, k=3) == pytest.approx(1.0)
    assert metrics.precision_at_k(ranked, k=1) == pytest.approx(1.0)
    assert metrics.recall_at_k(ranked, k=1) == pytest.approx(0.5)
