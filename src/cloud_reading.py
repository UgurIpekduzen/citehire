"""Read a job posting with a cloud model, when a person turned that on.

The local model skips names on some postings (7 postings, 2026-12-08:
recall 0.765 against 0.970 of the cloud model), so a person may choose to
have postings read in the cloud. It is off until then, needs a key of its
own, and every text goes through the cloud gate: the kill switch, the
setting and the scan of the posting. The extraction around the model is the
same, with its checks of quotes and protected words.

Whenever the cloud cannot be used (stopped, a person named in the posting,
no answer, an unusable answer) the local model reads the posting, and the
reason is told to the caller.

What it does not do: send a CV or anything a candidate wrote, log a key or
a text, or read the evaluation's keys. The key is kept in a file only its
owner can read, in clear, as the keys of `.env` are.
"""

import json
from collections.abc import Callable
from dataclasses import dataclass, replace
from pathlib import Path

import httpx

import config
from src import private_file
from src.guardrails.cloud_gate import (
    CloudGate,
    CloudRefusedError,
    CloudRequest,
    Provenance,
)
from src.knowledge import job_posting, not_skills, ollama

# The purpose the gate lets through while the setting is on.
PURPOSE = "posting-reading"
# The local server holds the answer to a schema; a cloud model is told the
# shape in words.
SHAPE = (
    '\n\nReply with one JSON object: {"title": string or null, '
    '"requirements": [{"skill": string, "importance": "required" or '
    '"preferred", "min_years": integer or null, "quote": string}]}'
)
# Why a posting was read locally though the cloud is on.
PAUSED = "paused"
IDENTITY = "identity"
UNREACHABLE = "unreachable"
ANSWER = "answer"

Extractor = Callable[[str], job_posting.Extraction]
Client = Callable[[str], str]


class CloudError(Exception):
    """The provider gave no usable answer; holds no text and no key."""


class OpenAIClient:
    """The function the gate calls: a prompt in, the model's text out."""

    def __init__(
        self, model: str, key: str, http: httpx.Client | None = None
    ) -> None:
        """Make a client of one model."""
        self.model = model
        self.key = key
        self.http = http or httpx.Client(timeout=config.CLOUD_READING_TIMEOUT)

    def __call__(self, prompt: str) -> str:
        """Ask the model for a JSON reply."""
        body = {
            "model": self.model,
            "messages": [{"role": "user", "content": prompt}],
            "response_format": {"type": "json_object"},
        }
        try:
            response = self.http.post(
                config.CLOUD_READING_URL,
                json=body,
                headers={"Authorization": f"Bearer {self.key}"},
            )
            if response.status_code != 200:
                raise CloudError(f"the server answered {response.status_code}")
            return response.json()["choices"][0]["message"]["content"] or ""
        except httpx.HTTPError as error:
            raise CloudError(type(error).__name__) from None
        except (ValueError, KeyError, IndexError, TypeError) as error:
            raise CloudError("the reply holds no text") from error


class CloudChat:
    """A chat of the extraction that asks a cloud model through the gate."""

    def __init__(self, gate: CloudGate, client: Client, purpose: str) -> None:
        """Keep the gate, the provider's client and why the text leaves."""
        self.gate = gate
        self.client = client
        self.purpose = purpose

    def ask(self, posting: str) -> str:
        """Ask about a posting; called by the gate with its text only."""
        return self.client(
            f"{job_posting.SYSTEM_PROMPT}{SHAPE}\n\nJob posting:\n\n{posting}"
        )

    def __call__(
        self, messages: list[dict], schema: dict, seed: int = 0
    ) -> ollama.ChatResult:
        """Answer like the local chat does.

        The gate scans the posting's text; the instructions around it are
        the application's own and are added after the scan.
        """
        posting = messages[-1]["content"].removeprefix("Job posting:\n\n")
        request = CloudRequest(posting, Provenance.POSTING, self.purpose)
        return ollama.ChatResult(self.gate.send(request, self.ask), 0, 0, 0.0)


class Settings:
    """The choice and the key, in a file only its owner can read."""

    def __init__(self, path: Path) -> None:
        """Remember where the file is; it need not exist."""
        self.path = path

    def read(self) -> tuple[bool, str]:
        """Return whether it is on and the key; off for a broken file."""
        try:
            kept = json.loads(self.path.read_text(encoding="utf-8"))
            return bool(kept["enabled"]), str(kept["key"])
        except (OSError, ValueError, KeyError, TypeError):
            return False, ""

    def write(self, enabled: bool, key: str) -> None:
        """Keep the choice and the key."""
        self.path.parent.mkdir(parents=True, exist_ok=True)
        private_file.prepare(self.path)
        self.path.write_text(
            json.dumps({"enabled": enabled, "key": key}), encoding="utf-8"
        )


def without_traits(
    extraction: job_posting.Extraction,
) -> job_posting.Extraction:
    """Move the personal traits of a cloud answer to the dropped items.

    Only the cloud answer: its long lists made one item of each trait.
    """
    kept, traits = [], []
    for item in extraction.requirements:
        if not_skills.is_trait(item.skill):
            traits.append(job_posting.Dropped(item.skill, "a personal trait"))
        else:
            kept.append(item)
    return replace(
        extraction,
        requirements=tuple(kept),
        dropped=(*extraction.dropped, *traits),
    )


@dataclass(frozen=True)
class Reading:
    """An extraction and who made it."""

    extraction: job_posting.Extraction
    read_by: str  # "local" or "cloud"
    skipped: str | None = None  # why the cloud was on and not used


class CloudReading:
    """The reading of postings as the person set it."""

    def __init__(
        self,
        settings: Settings,
        make_client: Callable[[str, str], Client] = OpenAIClient,
        audit_path: Path | None = None,
    ) -> None:
        """Keep the settings, how to make a client and where to audit."""
        self.settings = settings
        self.make_client = make_client
        self.audit_path = audit_path

    def enabled(self) -> bool:
        """Tell whether postings are to be read in the cloud."""
        enabled, key = self.settings.read()
        return enabled and bool(key)

    def state(self) -> dict:
        """Return what the interface shows; never the key."""
        _, key = self.settings.read()
        return {
            "enabled": self.enabled(),
            "has_key": bool(key),
            "model": config.CLOUD_READING_MODEL,
            "paused": config.cloud_paused(),
        }

    def update(self, enabled: bool | None, key: str | None) -> None:
        """Change the choice, the key or both.

        Raises:
            ValueError: If it is turned on with no key kept.
        """
        was_enabled, kept = self.settings.read()
        key = kept if key is None else key.strip()
        enabled = was_enabled if enabled is None else enabled
        if enabled and not key:
            raise ValueError("there is no key")
        self.settings.write(enabled, key)

    def forget_key(self) -> None:
        """Erase the key, which turns the cloud off."""
        self.settings.write(False, "")

    def extract(self, posting: str, local: Extractor) -> Reading:
        """Read a posting in the cloud when it is on, else locally."""
        if not self.enabled():
            return Reading(local(posting), "local")
        if config.cloud_paused():
            return Reading(local(posting), "local", PAUSED)
        _, key = self.settings.read()
        gate = CloudGate(self.audit_path, reading_enabled=self.enabled)
        chat = CloudChat(
            gate, self.make_client(config.CLOUD_READING_MODEL, key), PURPOSE
        )
        try:
            extraction = job_posting.extract(posting, chat=chat)
            return Reading(without_traits(extraction), "cloud")
        except CloudRefusedError:
            why = IDENTITY
        except CloudError:
            why = UNREACHABLE
        except job_posting.ExtractionError:
            why = ANSWER
        return Reading(local(posting), "local", why)
