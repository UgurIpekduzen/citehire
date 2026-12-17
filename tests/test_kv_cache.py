"""Tests for the KV cache measure's decision and server reading."""

from eval import kv_cache


def unit(ndcg: float, seconds: float, right: int = 100, errors: int = 0):
    """Make a kept run with the numbers the rule reads."""
    return {
        "ranking": {"ndcg": [ndcg] * 5, "seconds_per_cv": seconds},
        "probes": {"right": 46, "total": 58},
        "format": {
            "rows": [
                {"expected": "met", "given": "met" if i < right else "x"}
                for i in range(120)
            ]
        },
        "ocr": {"token_f1": 0.99, "errors": errors},
    }


def test_a_faster_setting_of_same_quality_wins() -> None:
    """Quality held and 10% faster becomes the default."""
    runs = {"default": unit(0.98, 4.0), "fa_q8": unit(0.98, 3.6)}
    assert "becomes the default" in kv_cache.verdicts(runs)[0]


def test_a_setting_that_is_not_faster_stays_out() -> None:
    """The same quality with no gain in time changes nothing."""
    runs = {"default": unit(0.98, 4.0), "fa_q8": unit(0.98, 3.95)}
    assert "stays out" in kv_cache.verdicts(runs)[0]


def test_an_ocr_error_blocks_a_setting() -> None:
    """One reading error means quality does not hold."""
    runs = {"default": unit(0.98, 4.0), "fa_q8": unit(0.98, 3.0, errors=1)}
    assert "does not hold" in kv_cache.verdicts(runs)[0]


def test_a_lost_cell_budget_is_kept() -> None:
    """Losing more than six format cells fails the quality rule."""
    runs = {"default": unit(0.98, 4.0), "fa_q8": unit(0.98, 3.0, right=90)}
    assert "does not hold" in kv_cache.verdicts(runs)[0]


def test_a_setting_is_read_from_the_start_line() -> None:
    """The value after the name is taken, an empty one stays empty."""
    line = "OLLAMA_FLASH_ATTENTION:false OLLAMA_KV_CACHE_TYPE: OLLAMA_X:1"
    assert kv_cache.config_value(line, "OLLAMA_FLASH_ATTENTION") == "false"
    assert kv_cache.config_value(line, "OLLAMA_KV_CACHE_TYPE") == ""
