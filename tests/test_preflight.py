import urllib.error

import pytest

import config
from src import preflight

DIGEST = "sha256:" + "a" * 64


@pytest.fixture(autouse=True)
def pinned_digest(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(config, "LLM_MODEL_DIGEST", DIGEST)


def test_version_must_equal_the_pinned_one() -> None:
    assert preflight.check_version(config.OLLAMA_VERSION).ok
    assert not preflight.check_version("0.0.1").ok


def test_missing_model_tells_how_to_pull_it() -> None:
    result = preflight.check_model({"models": []})
    assert not result.ok and "task pull-model" in result.detail


def test_model_digest_must_match() -> None:
    tags = {"models": [{"name": config.LLM_MODEL, "digest": DIGEST}]}
    assert preflight.check_model(tags).ok
    other = {"models": [{"name": config.LLM_MODEL, "digest": "sha256:b"}]}
    assert not preflight.check_model(other).ok


def test_unpinned_digest_fails(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(config, "LLM_MODEL_DIGEST", "")
    tags = {"models": [{"name": config.LLM_MODEL, "digest": DIGEST}]}
    result = preflight.check_model(tags)
    assert not result.ok and "not pinned" in result.detail


def loaded(window: int | None) -> dict:
    """Make the /api/ps answer for a loaded model."""
    entry: dict = {"name": config.LLM_MODEL}
    if window is not None:
        entry["context_length"] = window
    return {"models": [entry]}


def test_reported_window_must_equal_the_configured_one() -> None:
    assert preflight.check_context(loaded(config.LLM_CONTEXT_LENGTH)).ok
    assert not preflight.check_context(loaded(4096)).ok
    assert not preflight.check_context(loaded(None)).ok
    assert not preflight.check_context({"models": []}).ok


@pytest.mark.parametrize(
    ("evaluated", "expected"),
    [
        (config.LLM_CONTEXT_LENGTH, True),
        (int(config.LLM_CONTEXT_LENGTH * 0.95), True),
        (4096, False),
        (2048, False),
        (config.LLM_CONTEXT_LENGTH + 500, False),
    ],
)
def test_cut_must_land_at_the_configured_window(
    evaluated: int, expected: bool
) -> None:
    assert preflight.check_cut(evaluated).ok is expected


def test_filler_prompts_never_share_a_prefix() -> None:
    first = preflight.filler_prompt(40)
    second = preflight.filler_prompt(40)
    assert first.split("\n")[0] != second.split("\n")[0]
    assert len(first.split()) > 40


def refuse(*args: object, **kwargs: object) -> dict:
    """Stand in for a server that cannot be reached."""
    raise urllib.error.URLError("connection refused")


def correct_server(method: str, path: str, body: dict | None = None) -> dict:
    """Stand in for a server that is set up as the project expects."""
    window = config.LLM_CONTEXT_LENGTH
    answers = {
        "/api/version": {"version": config.OLLAMA_VERSION},
        "/api/tags": {
            "models": [{"name": config.LLM_MODEL, "digest": DIGEST}]
        },
        "/api/generate": {"prompt_eval_count": window},
        "/api/ps": loaded(window),
    }
    return answers[path]


def test_unreachable_server_is_one_failure_with_a_hint(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(preflight, "call", refuse)
    results = preflight.run()
    assert len(results) == 1 and not results[0].ok
    assert "task up" in results[0].detail


def test_all_checks_pass_against_a_correct_server(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(preflight, "call", correct_server)
    results = preflight.run()
    assert [r.ok for r in results] == [True, True, True, True]


def server_without_the_model(
    method: str, path: str, body: dict | None = None
) -> dict:
    """Stand in for a server where the model has not been pulled."""
    answers = {
        "/api/version": {"version": config.OLLAMA_VERSION},
        "/api/tags": {"models": []},
    }
    return answers[path]


def test_missing_model_skips_the_checks_that_need_it(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(preflight, "call", server_without_the_model)
    results = preflight.run()
    assert [r.name for r in results] == ["ollama version", "model digest"]
    assert results[1].ok is False and "task pull-model" in results[1].detail
