import json
import urllib.request

import pytest

import config
from src.knowledge import ollama


def message(text: str) -> list[dict]:
    return [{"role": "user", "content": text}]


def test_a_prompt_that_may_not_fit_is_refused_before_sending(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls = []
    monkeypatch.setattr(
        urllib.request, "urlopen", lambda *a, **k: calls.append(1)
    )
    too_long = "x" * int(config.LLM_CONTEXT_LENGTH * ollama.CHARS_PER_TOKEN)
    with pytest.raises(ollama.PromptTooLongError):
        ollama.chat(message(too_long))
    assert calls == []


def test_a_short_prompt_passes_the_check() -> None:
    assert ollama.check_fits(message("short")) < 10


class Reply:
    """A stand-in for an HTTP response."""

    def __init__(self, payload: dict) -> None:
        self.payload = payload

    def __enter__(self) -> "Reply":
        return self

    def __exit__(self, *exc_info: object) -> None:
        return None

    def read(self) -> bytes:
        return json.dumps(self.payload).encode()


def answer(prompt: int, output: int) -> dict:
    return {
        "message": {"content": "{}"},
        "prompt_eval_count": prompt,
        "eval_count": output,
    }


def test_a_full_window_is_reported_as_a_cut_prompt(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        urllib.request,
        "urlopen",
        lambda *a, **k: Reply(answer(config.LLM_CONTEXT_LENGTH, 5)),
    )
    with pytest.raises(ollama.TruncatedPromptError):
        ollama.chat(message("short"))


def test_a_normal_answer_returns_the_counts(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        urllib.request, "urlopen", lambda *a, **k: Reply(answer(300, 120))
    )
    result = ollama.chat(message("short"))
    assert (result.prompt_tokens, result.output_tokens) == (300, 120)


def refuse(*args: object, **kwargs: object) -> None:
    raise ConnectionRefusedError("refused")


def test_an_unreachable_server_is_one_clear_error(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(urllib.request, "urlopen", refuse)
    with pytest.raises(ollama.OllamaError):
        ollama.chat(message("short"))


def server_is_up() -> bool:
    try:
        urllib.request.urlopen(config.OLLAMA_URL + "/api/version", timeout=2)
    except OSError:
        return False
    return True


CALIBRATION_TEXTS = {
    "plain": "We are looking for a backend engineer. Required: Python. " * 8,
    "symbols": "2019-2023: Led a team of 6 (40% faster); SLA 99.95%; v3.12.1. "
    * 8,
    "skills": "Python, PostgreSQL, Kubernetes, CI/CD, Docker, Terraform, AWS. "
    * 8,
    "turkish": "Python ve PostgreSQL bilen bir yazılım mühendisi arıyoruz. "
    * 8,
}


@pytest.mark.skipif(not server_is_up(), reason="needs the model server")
@pytest.mark.parametrize("kind", list(CALIBRATION_TEXTS))
def test_the_token_estimate_is_never_below_the_servers_count(
    kind: str,
) -> None:
    # The guard against silent truncation is only as good as this bound.
    text = CALIBRATION_TEXTS[kind]
    base = ollama.chat(message("x"), num_predict=1).prompt_tokens
    actual = ollama.chat(message(text), num_predict=1).prompt_tokens - base
    assert ollama.estimate_tokens(text) >= actual
