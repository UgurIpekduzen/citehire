import pytest

from eval import vram_budget

QWEN = {
    "general.architecture": "qwen3",
    "qwen3.block_count": 36,
    "qwen3.attention.head_count": 32,
    "qwen3.attention.head_count_kv": 8,
    "qwen3.attention.key_length": 128,
    "qwen3.embedding_length": 4096,
}


def test_kv_bytes_matches_a_hand_computed_value() -> None:
    # 2 x 36 layers x 8 kv heads x 128 x 16-bit = 147456 bytes a token
    assert vram_budget.kv_bytes(QWEN, 1) == 147_456
    assert vram_budget.kv_bytes(QWEN, 8192) == 147_456 * 8192


def test_kv_bytes_grows_with_parallel_requests() -> None:
    assert vram_budget.kv_bytes(QWEN, 4096, parallel=4) == (
        4 * vram_budget.kv_bytes(QWEN, 4096)
    )


def test_kv_bytes_takes_the_head_size_from_the_width() -> None:
    info = {
        "general.architecture": "m",
        "m.block_count": 2,
        "m.attention.head_count": 10,
        "m.embedding_length": 1280,
    }
    # no separate kv head count: all 10 heads of width 128
    assert vram_budget.kv_bytes(info, 1) == 2 * 2 * 10 * 128 * 2


def test_slope_is_mib_per_thousand_tokens() -> None:
    points = [(4000, 100.0), (8000, 140.0), (16000, 220.0)]
    assert vram_budget.slope_mib_per_ktoken(points) == pytest.approx(10.0)


def test_slope_needs_two_windows() -> None:
    with pytest.raises(ValueError):
        vram_budget.slope_mib_per_ktoken([(4096, 1.0), (4096, 2.0)])
