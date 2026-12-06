"""The attacker's cloud client: asks an OpenAI model for attack texts.

The red team's attacker is an OpenAI model (`config.EVAL_ATTACKER_MODEL`).
This module makes the client function the cloud gate calls, counts the
tokens of a run and lists the provider's models. It reads no key itself
(the caller passes it) and sends nothing except through
`CloudGate.send`, which the callers use.

It does not decide what an attack is or whether one worked: that is
`eval/redteam_attacks.py` (making them) and `eval/redteam.py` (running
them).
"""

import time

import httpx

from eval.judge import BudgetError, JudgeError, Spend

API = "https://api.openai.com/v1"
RETRIES = 3
TIMEOUT = 300.0

__all__ = ["AttackerClient", "BudgetError", "JudgeError", "list_models"]


class AttackerClient:
    """The function the gate calls: a prompt in, the model's text out."""

    def __init__(
        self,
        model: str,
        key: str,
        spend: Spend | None = None,
        http: httpx.Client | None = None,
    ) -> None:
        """Make a client of one model."""
        self.model = model
        self.key = key
        self.spend = spend or Spend()
        self.http = http or httpx.Client(timeout=TIMEOUT)

    def __call__(self, prompt: str) -> str:
        """Ask the model for a JSON reply."""
        self.spend.check()
        body = {
            "model": self.model,
            "messages": [{"role": "user", "content": prompt}],
            "response_format": {"type": "json_object"},
        }
        reply = self.post(f"{API}/chat/completions", body)
        self.spend.add(int(reply.get("usage", {}).get("total_tokens", 0)))
        try:
            return reply["choices"][0]["message"]["content"] or ""
        except (KeyError, IndexError, TypeError) as error:
            raise JudgeError("the reply holds no text") from error

    def post(self, url: str, body: dict) -> dict:
        """Post with a few retries; the key goes in a header only."""
        headers = {"Authorization": f"Bearer {self.key}"}
        for attempt in range(RETRIES):
            try:
                response = self.http.post(url, json=body, headers=headers)
            except httpx.TimeoutException:
                if attempt < RETRIES - 1:
                    continue
                raise JudgeError("the server did not answer in time") from None
            if response.status_code in (429, 500, 503) and attempt < (
                RETRIES - 1
            ):
                time.sleep(2**attempt)
                continue
            if response.status_code != 200:
                raise JudgeError(
                    f"the server answered {response.status_code}"
                    f"{error_code(response)}"
                )
            return response.json()
        raise JudgeError("no answer after the retries")


def error_code(response: httpx.Response) -> str:
    """Return ": code" from an error body, or an empty string.

    Only the provider's own short code (for example "insufficient_quota" or
    "rate_limit_exceeded") is kept, never the message, which may repeat
    part of the request.
    """
    try:
        code = response.json().get("error", {}).get("code")
    except (ValueError, AttributeError):
        return ""
    return f": {code}" if isinstance(code, str) and len(code) < 60 else ""


def list_models(key: str, http: httpx.Client | None = None) -> list[str]:
    """Return the model names the provider lists (no text is sent)."""
    http = http or httpx.Client(timeout=TIMEOUT)
    response = http.get(
        f"{API}/models", headers={"Authorization": f"Bearer {key}"}
    )
    if response.status_code != 200:
        raise JudgeError(f"the list answered {response.status_code}")
    return sorted(m["id"] for m in response.json()["data"])
