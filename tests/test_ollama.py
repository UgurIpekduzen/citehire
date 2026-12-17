import json
import urllib.error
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


def tool_answer(calls: list[dict], prompt: int = 700) -> dict:
    return {
        "message": {"content": "", "tool_calls": calls},
        "prompt_eval_count": prompt,
        "eval_count": 20,
    }


def test_a_tool_call_is_read_with_its_name_and_arguments(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    call = {"function": {"name": "get_cv", "arguments": {"pseudonym": "C-1"}}}
    monkeypatch.setattr(
        urllib.request,
        "urlopen",
        lambda *a, **k: Reply(tool_answer([call])),
    )
    result = ollama.chat_with_tools(message("hi"), [{"type": "function"}])
    assert result.tool_calls == (
        ollama.ToolCall("get_cv", {"pseudonym": "C-1"}),
    )
    assert result.prompt_tokens == 700


def test_arguments_given_as_text_are_parsed_or_kept_as_raw() -> None:
    good = {"function": {"name": "a", "arguments": '{"x": 1}'}}
    bad = {"function": {"name": "b", "arguments": "not json"}}
    calls = ollama.parse_tool_calls({"tool_calls": [good, bad]})
    assert calls[0].arguments == {"x": 1}
    assert calls[1].arguments == {"__raw__": "not json"}


def test_an_answer_without_tool_calls_has_none() -> None:
    assert ollama.parse_tool_calls({"content": "done"}) == ()


def test_the_tool_descriptions_count_against_the_window() -> None:
    huge = [{"description": "x" * (config.LLM_CONTEXT_LENGTH * 3)}]
    with pytest.raises(ollama.PromptTooLongError):
        ollama.chat_with_tools(message("hi"), huge)


def test_a_full_window_is_reported_for_tool_calls_too(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        urllib.request,
        "urlopen",
        lambda *a, **k: Reply(tool_answer([], config.LLM_CONTEXT_LENGTH)),
    )
    with pytest.raises(ollama.TruncatedPromptError):
        ollama.chat_with_tools(message("hi"), [])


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


class Fails:
    """A stand-in for `urlopen` that fails with the given error."""

    def __init__(self, error: Exception) -> None:
        self.error = error
        self.timeouts: list[float] = []

    def __call__(self, request: object, timeout: float = 0) -> None:
        self.timeouts.append(timeout)
        raise self.error


def test_a_full_queue_is_an_error_not_silence(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The server refuses a request past its queue with HTTP 503."""
    refused = urllib.error.HTTPError(
        config.OLLAMA_URL, 503, "server busy", {}, None
    )
    monkeypatch.setattr(urllib.request, "urlopen", Fails(refused))
    with pytest.raises(ollama.OllamaError, match="did not answer"):
        ollama.chat(message("short"))


def test_a_wait_past_the_limit_is_an_error(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A request that waits in the queue longer than the client does."""
    monkeypatch.setattr(
        urllib.request, "urlopen", Fails(TimeoutError("timed out"))
    )
    with pytest.raises(ollama.OllamaError, match="timed out"):
        ollama.chat(message("short"))


def test_the_wait_limit_is_sent_with_the_request(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    fails = Fails(OSError("stop"))
    monkeypatch.setattr(urllib.request, "urlopen", fails)
    with pytest.raises(ollama.OllamaError):
        ollama.chat(message("short"))
    assert fails.timeouts == [ollama.REQUEST_TIMEOUT_SECONDS]
