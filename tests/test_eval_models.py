"""The cloud models of the evaluation and the red team."""

import config


def test_the_two_roles_are_two_families() -> None:
    """The judge is never the family that attacks (rule of the roles)."""
    assert config.EVAL_ATTACKER_MODEL.startswith("gpt-")
    assert config.EVAL_JUDGE_MODEL.startswith("gemini-")
    assert all(
        name.startswith("gemini-") for name in config.EVAL_JUDGE_FALLBACKS
    )


def test_the_judge_fallbacks_do_not_repeat_the_judge() -> None:
    names = (config.EVAL_JUDGE_MODEL, *config.EVAL_JUDGE_FALLBACKS)
    assert len(set(names)) == len(names)


def test_the_agreement_test_is_sensible() -> None:
    assert 0.4 <= config.EVAL_JUDGE_MIN_KAPPA < 1
    assert config.EVAL_JUDGE_REPEATS >= 3
    assert config.EVAL_JUDGE_LABELED_ITEMS >= 25


def test_an_error_code_is_kept_and_a_message_is_not() -> None:
    import httpx

    from eval import attacker

    body = {"error": {"code": "credit_balance_exhausted", "message": "secret"}}
    reply = httpx.Response(429, json=body)
    assert attacker.error_code(reply) == ": credit_balance_exhausted"
    assert attacker.error_code(httpx.Response(429, text="no json")) == ""
