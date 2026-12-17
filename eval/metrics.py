"""Ranking metrics: nDCG, precision and recall at k, and a summary.

Pure functions of graded relevance lists; nothing here knows the golden
set, a ranker or a model. `ranked` always means the relevance grades of
the candidates in the order the system put them, best first.

nDCG is the main metric of the project. It reads the whole order and the
grades, so it separates a system that puts a grade 3 first from one that
puts it fourth. Precision and recall at k read only which candidates are
in the first k, not their order inside it, and count a candidate as
relevant or not (RELEVANT_GRADE). With a pool of six candidates and k = 5
precision can take only a few values (0.4 and 0.6 when three candidates
are relevant), so it cannot tell two systems apart finely. Recall at k is
1 whenever k is not smaller than the pool.
"""

import math
import random
from dataclasses import dataclass

# Grades from this one up count as relevant for precision at k. In the
# golden set 3 meets every required skill and 2 misses one of them.
RELEVANT_GRADE = 2
# Below this many examples a bootstrap interval says nothing, so the
# summary gives the range instead.
MIN_FOR_INTERVAL = 10
BOOTSTRAP_RESAMPLES = 10_000
CONFIDENCE = 0.95


def dcg(ranked: list[int], k: int) -> float:
    """Discounted cumulative gain of the first k grades.

    The gain is 2**grade - 1, so a grade 3 is worth much more than two
    grade 1 candidates, as in the usual form of the metric.
    """
    return sum(
        (2**grade - 1) / math.log2(position + 2)
        for position, grade in enumerate(ranked[:k])
    )


def ndcg_at_k(ranked: list[int], k: int = 5) -> float:
    """Normalised DCG: the ranking's DCG over the best possible one.

    Args:
        ranked: Relevance grades in the system's order.
        k: How many top positions count.

    Returns:
        A value from 0 to 1; 1 means the best possible order for the pool.

    Raises:
        ValueError: If no candidate has a grade above 0, because the best
            possible DCG is then 0 and the ratio is not defined.
    """
    ideal = dcg(sorted(ranked, reverse=True), k)
    if ideal == 0:
        raise ValueError("no relevant candidate in the pool")
    return dcg(ranked, k) / ideal


def precision_at_k(ranked: list[int], k: int = 5) -> float:
    """Share of the first k positions that hold a relevant candidate.

    The share is taken over k even when the pool is smaller, so a short
    pool cannot score higher than a long one.
    """
    hits = sum(grade >= RELEVANT_GRADE for grade in ranked[:k])
    return hits / k


def recall_at_k(ranked: list[int], k: int = 5) -> float:
    """Share of the relevant candidates that stand in the first k places.

    Raises:
        ValueError: If no candidate is relevant, because the share is
            then not defined.
    """
    relevant = sum(grade >= RELEVANT_GRADE for grade in ranked)
    if relevant == 0:
        raise ValueError("no relevant candidate in the pool")
    hits = sum(grade >= RELEVANT_GRADE for grade in ranked[:k])
    return hits / relevant


def order_by_score(scores: list[float]) -> list[int]:
    """Return candidate indices, highest score first.

    Equal scores keep the order of the given list, so the caller must
    give the candidates in a neutral (shuffled) order; the evaluation
    does that.
    """
    return sorted(range(len(scores)), key=lambda i: -scores[i])


@dataclass(frozen=True)
class Summary:
    """The mean of a metric over examples, with its spread."""

    mean: float
    n: int
    low: float
    high: float
    kind: str  # "ci" for a bootstrap interval, "range" for min and max


def summarize(values: list[float], seed: int = 0) -> Summary:
    """Summarise per-example values.

    With MIN_FOR_INTERVAL or more values the spread is a 95% bootstrap
    interval of the mean; with fewer it is the plain range, because a
    bootstrap over a handful of values only looks precise.

    Raises:
        ValueError: If the list is empty.
    """
    if not values:
        raise ValueError("no values to summarise")
    mean = sum(values) / len(values)
    if len(values) < MIN_FOR_INTERVAL:
        return Summary(mean, len(values), min(values), max(values), "range")
    rng = random.Random(seed)
    means = sorted(
        sum(rng.choices(values, k=len(values))) / len(values)
        for _ in range(BOOTSTRAP_RESAMPLES)
    )
    edge = (1 - CONFIDENCE) / 2
    low = means[int(edge * BOOTSTRAP_RESAMPLES)]
    high = means[int((1 - edge) * BOOTSTRAP_RESAMPLES) - 1]
    return Summary(mean, len(values), low, high, "ci")
