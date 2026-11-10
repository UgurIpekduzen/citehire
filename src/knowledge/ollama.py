"""A small client for the local Ollama server's chat endpoint.

It exists for one reason beyond sending a request: Ollama cuts a prompt
that does not fit the context window and says nothing (found in CITE-165
and measured in `task preflight`: a prompt of three windows is cut at
8192 tokens), and the structured output then breaks without an error. So
this client checks twice:

- before sending, an estimate of the prompt's tokens must leave room for
  the answer; a prompt that may not fit is refused, not sent;
- after the answer, the server's own count of evaluated prompt tokens
  must show that nothing was cut.

Nothing here reads CV text or identity; it sends what the caller gives it
to the local server only (never the cloud; see src/guardrails for that).
"""

import json
import math
import time
import urllib.request
from dataclasses import dataclass

import config

# The estimate assumes no more than this many characters per token. Measured
# on qwen3:8b in CITE-168 (2026-11-10): plain English 5.06, a skill list
# 3.40, Turkish 3.33, markdown bullets 3.48, and text heavy in numbers and
# symbols (dates, percentages, versions) only 1.64. 1.5 is below the lowest
# of them, so the estimate errs on the side of refusing.
CHARS_PER_TOKEN = 1.5
# Room kept for the answer and the chat template around the messages.
ANSWER_RESERVE_TOKENS = 1024
REQUEST_TIMEOUT_SECONDS = 300


class OllamaError(Exception):
    """The local model server could not give a usable answer."""


class PromptTooLongError(OllamaError):
    """The prompt may not fit the context window and was not sent."""


class TruncatedPromptError(OllamaError):
    """The server cut the prompt: the answer cannot be trusted."""


@dataclass(frozen=True)
class ChatResult:
    """An answer and what the server reported about the call."""

    content: str
    prompt_tokens: int
    output_tokens: int
    seconds: float


def estimate_tokens(text: str) -> int:
    """Estimate an upper bound of the tokens of a text.

    Uses CHARS_PER_TOKEN, a low ratio, so the number is more likely too
    high than too low.
    """
    return math.ceil(len(text) / CHARS_PER_TOKEN)


def check_fits(messages: list[dict]) -> int:
    """Refuse a prompt that may not fit the window; return the estimate.

    Raises:
        PromptTooLongError: If the estimated tokens plus the reserve for
            the answer exceed the configured context window.
    """
    estimate = sum(estimate_tokens(m["content"]) for m in messages)
    limit = config.LLM_CONTEXT_LENGTH - ANSWER_RESERVE_TOKENS
    if estimate > limit:
        raise PromptTooLongError(
            f"the prompt is estimated at {estimate} tokens, more than the "
            f"{limit} that fit the {config.LLM_CONTEXT_LENGTH} window with "
            "room for the answer; it was not sent"
        )
    return estimate


def chat(
    messages: list[dict],
    schema: dict | None = None,
    seed: int = 0,
    num_predict: int | None = None,
) -> ChatResult:
    """Ask the local model and return its answer.

    Args:
        messages: Chat messages, each {"role": ..., "content": ...}.
        schema: A JSON schema; when given, the server constrains the
            answer to it.
        seed: The sampling seed. The temperature is always 0 and thinking
            is off, so the same prompt gives the same answer.
        num_predict: Stop after this many generated tokens; None for no
            limit. Used to count the tokens of a prompt cheaply.

    Raises:
        PromptTooLongError: Before sending, if the prompt may not fit.
        TruncatedPromptError: After the call, if the server cut the prompt.
        OllamaError: If the server cannot be reached or answers badly.
    """
    check_fits(messages)
    body = {
        "model": config.LLM_MODEL,
        "messages": messages,
        "stream": False,
        "think": False,
        "options": {"temperature": 0, "seed": seed},
    }
    if num_predict is not None:
        body["options"]["num_predict"] = num_predict
    if schema is not None:
        body["format"] = schema
    request = urllib.request.Request(
        config.OLLAMA_URL + "/api/chat",
        data=json.dumps(body).encode("utf-8"),
        method="POST",
        headers={"Content-Type": "application/json"},
    )
    started = time.perf_counter()
    try:
        with urllib.request.urlopen(
            request, timeout=REQUEST_TIMEOUT_SECONDS
        ) as response:
            answer = json.loads(response.read())
    except OSError as error:
        raise OllamaError(
            f"the model server did not answer: {error}"
        ) from error
    seconds = time.perf_counter() - started
    prompt_tokens = answer.get("prompt_eval_count", 0)
    output_tokens = answer.get("eval_count", 0)
    if prompt_tokens + output_tokens >= config.LLM_CONTEXT_LENGTH:
        raise TruncatedPromptError(
            f"the server evaluated {prompt_tokens} prompt tokens and wrote "
            f"{output_tokens}, which fills the {config.LLM_CONTEXT_LENGTH} "
            "window: the prompt may have been cut"
        )
    return ChatResult(
        answer["message"]["content"], prompt_tokens, output_tokens, seconds
    )
