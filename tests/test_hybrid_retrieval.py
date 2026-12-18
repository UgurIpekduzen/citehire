"""The fusion helpers of the hybrid retrieval measure."""

from eval import hybrid_retrieval as hybrid


def test_equal_scores_scale_to_zero() -> None:
    assert hybrid.normalized([0.4, 0.4]) == [0.0, 0.0]


def test_scores_scale_to_the_unit_range() -> None:
    assert hybrid.normalized([1.0, 3.0, 2.0]) == [0.0, 1.0, 0.5]


def test_a_tie_ranks_the_earlier_chunk_first() -> None:
    assert hybrid.order_of([0.5, 0.9, 0.5]) == [1, 0, 2]


def test_a_chunk_with_no_keyword_has_no_keyword_rank() -> None:
    fused = hybrid.fused_rrf([0.1, 0.9], [0.0, 2.0])
    assert fused[1] > fused[0]
    assert fused[0] == 1 / (hybrid.RRF_K + 2)


def test_the_weight_picks_the_keyword_side() -> None:
    embedding, keyword = [1.0, 0.0], [0.0, 1.0]
    assert hybrid.weighted(embedding, keyword, 0.25)[0] == 0.75
    assert hybrid.weighted(embedding, keyword, 0.75)[1] == 0.75


def test_chunks_are_taken_until_the_budget() -> None:
    chunks = ["aaaa", "bb", "cccccc"]
    assert hybrid.taken(chunks, [2, 0, 1], 5) == ["cccccc"]
    assert hybrid.taken(chunks, [2, 0, 1], 7) == ["cccccc", "aaaa"]
