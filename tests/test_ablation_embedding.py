"""The embedding ablation: fusion, coverage mixing and the rule."""

import pytest

from eval import ablation_embedding as ab


def test_rrf_prefers_what_both_lists_rank_high() -> None:
    fused = ab.rrf([3.0, 2.0, 1.0], [1.0, 3.0, 2.0])
    assert fused[1] > fused[0] > fused[2]


def test_unit_vector_has_length_one() -> None:
    vector = ab.unit([3.0, 4.0])
    assert sum(x * x for x in vector) == pytest.approx(1.0)


def test_a_pair_key_hides_the_text() -> None:
    key = ab.key_of("a posting", "a cv")
    assert "posting" not in key and len(key) == 16


def test_coverage_alone_keeps_the_coverage_order() -> None:
    table = {ab.key_of("p", "x"): 0.2, ab.key_of("p", "y"): 0.9}
    scores = ab.with_coverage(table, None, 0.0, "p", ["x", "y"])
    assert scores == [0.2, 0.9]


def _record(coverage: float, embedded: float) -> dict:
    """Make a measurement where the first model is the one varied."""
    found = {
        "BM25": {"mean": 0.75},
        "coverage": {"mean": coverage},
    }
    for model in ab.MODELS:
        found[f"{model} alone"] = {"mean": 0.88}
        found[f"{model} + BM25, RRF"] = {"mean": 0.8}
        for share in ab.SHARES:
            found[f"coverage + {share} {model}"] = {"mean": embedded}
    return {"settings": found}


def test_a_gain_under_the_margin_falls() -> None:
    verdict = ab.decision(_record(0.979, 0.994))
    assert not verdict[ab.MODELS[0]]["stays"]


def test_a_gain_over_the_margin_stays() -> None:
    verdict = ab.decision(_record(0.90, 0.95))
    assert verdict[ab.MODELS[0]]["stays"]
