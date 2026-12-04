"""Start-up checks of the local model server.

Ollama cuts input that does not fit its context window and says nothing,
so the structured output of a long job posting or CV breaks without an
error. These checks make the setting visible and fail loudly:

- the server runs the pinned Ollama version;
- the model on disk is the pinned build (its digest is the same);
- the server reports the configured context window;
- a prompt far longer than the window is cut at that window and not at
  another one, which proves the setting is in force and not only written
  down.

`task check` runs them. The application is to run them before it starts
and to stay closed when one fails. Nothing here reads CV text: the long
prompt is filler.
"""

import json
import sys
import urllib.error
import urllib.request
import uuid
from dataclasses import dataclass, field

import config

# The behaviour check sends this many times the window in filler words.
OVERFLOW_FACTOR = 3
# The cut must land within this share of the configured window.
WINDOW_TOLERANCE = 0.1
# Loading the model and reading a full window take a while on first use.
REQUEST_TIMEOUT_SECONDS = 300


@dataclass(frozen=True)
class Result:
    """The outcome of one check."""

    name: str
    ok: bool
    detail: str
    # The values behind the detail, for a page that writes the detail in
    # its own language: a `state` word and the numbers or names it names.
    facts: dict = field(default_factory=dict)


def check_version(reported: str) -> Result:
    """Compare the running server version with the pinned one."""
    ok = reported == config.OLLAMA_VERSION
    return Result(
        "ollama version",
        ok,
        f"running {reported}, pinned {config.OLLAMA_VERSION}",
        {"running": reported, "pinned": config.OLLAMA_VERSION},
    )


def check_model(tags: dict) -> Result:
    """Find the model on disk and compare its digest with the pinned one.

    Args:
        tags: The answer of the /api/tags call.
    """
    found = [
        m for m in tags.get("models", []) if m["name"] == config.LLM_MODEL
    ]
    if not found:
        return Result(
            "model digest",
            False,
            f"{config.LLM_MODEL} is not pulled; run `task pull-model`",
            {"state": "missing", "model": config.LLM_MODEL},
        )
    digest = found[0]["digest"]
    if not config.LLM_MODEL_DIGEST:
        return Result(
            "model digest",
            False,
            f"not pinned; found {digest}",
            {"state": "unpinned", "digest": digest},
        )
    ok = digest == config.LLM_MODEL_DIGEST
    return Result(
        "model digest",
        ok,
        "matches the pinned build" if ok else f"found {digest}, differs",
        {"state": "matches" if ok else "differs", "digest": digest},
    )


def check_context(processes: dict) -> Result:
    """Read the context window the server reports for the loaded model.

    Args:
        processes: The answer of the /api/ps call, made after the model
            has been loaded.
    """
    loaded = [
        m for m in processes.get("models", []) if m["name"] == config.LLM_MODEL
    ]
    if not loaded:
        return Result(
            "context window (reported)",
            False,
            "model not loaded",
            {"state": "not_loaded"},
        )
    window = loaded[0].get("context_length")
    ok = window == config.LLM_CONTEXT_LENGTH
    return Result(
        "context window (reported)",
        ok,
        f"server reports {window}, configured {config.LLM_CONTEXT_LENGTH}",
        {"reported": window, "configured": config.LLM_CONTEXT_LENGTH},
    )


def check_cut(evaluated: int) -> Result:
    """Check where a prompt far longer than the window was cut.

    Args:
        evaluated: How many prompt tokens the server evaluated for it.
    """
    window = config.LLM_CONTEXT_LENGTH
    low = int(window * (1 - WINDOW_TOLERANCE))
    ok = low <= evaluated <= window
    return Result(
        "context window (measured)",
        ok,
        f"a prompt of about {OVERFLOW_FACTOR} windows was cut at {evaluated} "
        f"tokens; expected between {low} and {window}",
    )


def call(method: str, path: str, body: dict | None = None) -> dict:
    """Call the Ollama API and return its JSON answer."""
    data = None if body is None else json.dumps(body).encode("utf-8")
    request = urllib.request.Request(
        config.OLLAMA_URL + path,
        data=data,
        method=method,
        headers={"Content-Type": "application/json"},
    )
    with urllib.request.urlopen(
        request, timeout=REQUEST_TIMEOUT_SECONDS
    ) as response:
        return json.loads(response.read())


def filler_prompt(words: int) -> str:
    """Make a prompt of many words that has not been seen by the server.

    The random first line keeps the server from reusing a cached prefix,
    which would hide part of the prompt from the token count.
    """
    return f"{uuid.uuid4().hex}\n" + " ".join(
        ["alpha beta gamma delta"] * (words // 4)
    )


def model_is_pulled(tags: dict) -> bool:
    """Tell whether the configured model is on the server's disk."""
    return any(m["name"] == config.LLM_MODEL for m in tags.get("models", []))


def measure_window() -> list[Result]:
    """Load the model and check the context window two ways.

    One request loads the model and shows where a long prompt is cut; the
    options leave the window to the server's own setting. Then the server
    is asked which window it reports for the loaded model.
    """
    measured = call(
        "POST",
        "/api/generate",
        {
            "model": config.LLM_MODEL,
            "prompt": filler_prompt(
                config.LLM_CONTEXT_LENGTH * OVERFLOW_FACTOR
            ),
            "stream": False,
            "options": {"num_predict": 1, "temperature": 0},
        },
    )
    return [
        check_context(call("GET", "/api/ps")),
        check_cut(measured["prompt_eval_count"]),
    ]


def run() -> list[Result]:
    """Run every check against the configured server.

    Returns:
        One result per check. When the server cannot be reached the list
        holds that one failure; when the model is missing the checks that
        need it are left out, and the model result says why.
    """
    try:
        results = [check_version(call("GET", "/api/version")["version"])]
        tags = call("GET", "/api/tags")
        results.append(check_model(tags))
        if model_is_pulled(tags):
            results.extend(measure_window())
    except urllib.error.HTTPError as error:
        return [
            Result(
                "ollama request", False, f"HTTP {error.code}: {error.reason}"
            )
        ]
    except (urllib.error.URLError, TimeoutError) as error:
        return [Result("ollama reachable", False, f"{error}; run `task up`")]
    return results


def main() -> int:
    """Run the checks, print one line each and return the exit code."""
    results = run()
    for result in results:
        mark = "ok  " if result.ok else "FAIL"
        print(f"{mark} {result.name}: {result.detail}")
    return 0 if all(result.ok for result in results) else 1


if __name__ == "__main__":
    sys.exit(main())
