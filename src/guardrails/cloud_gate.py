"""The single gate every request to a cloud model must pass.

CLAUDE.md, working rule 9: the evaluation and the red team call a cloud
model, and the application only to read a job posting when a person turned
that on; a cloud request holds fully generated synthetic text and
passes the identity scan, Kaggle text taken as it is stays local (a text
made new from counts of titles and skills and Faker values is
generated), and `DATA_MODE=real` and `CITEHIRE_CLOUD_PAUSED=1` close
every cloud call. This module turns that rule into code.

A caller does not talk to a cloud client directly. It builds a
`CloudRequest` and calls `CloudGate.send(request, client)`; the gate
decides first and the client is called only when the answer is yes. The
checks, in order:

1. the settings allow the cloud (config.cloud_allowed: not real mode, not
   paused; an unreadable DATA_MODE closes the gate as well);
2. the request says its text is generated synthetic text, or a published
   job advertisement sent to measure the extraction (decided 2026-12-08:
   an advertisement is no candidate's data); nothing else leaves
   (Kaggle-derived or unlabeled text is refused);
3. the identity scan finds nothing in the text (a posting has a scan of
   its own, src/identity/posting_scan.py: its people are the recruiter and
   the contact, not a candidate).

The application's reading of a posting (src/cloud_reading.py, purpose
"posting-reading") has rules of its own in place of the first two: real
mode does not close it, since that mode guards candidates' data and a
posting is none, but the kill switch does, and the person's setting must be
on.

Every decision, allowed or refused, is appended to the audit record with
its purpose, source, decision, reason and the length of the text. The text
itself is never recorded.

The gate does not read an API key. The client is made by the caller: the
evaluation code, which alone reads the EVAL_* variables, or the reading of
postings with the application's own key. A test keeps every other module
of src/ from importing this one. The fallback rule for a lost local server
lives in eval/fallback.py and sends through this gate.
"""

import json
import time
from collections.abc import Callable
from dataclasses import dataclass
from enum import Enum
from pathlib import Path

import config
from src.identity import posting_scan
from src.identity import scan as identity_scan


class Provenance(Enum):
    """Where the text of a request comes from."""

    GENERATED = "generated"  # written by hand or made with Faker
    KAGGLE = "kaggle"  # Kaggle text as it is (golden set): local only
    # A published job advertisement: for the purpose "eval" only, to compare
    # models on the extraction. Never a CV or anything a candidate wrote.
    POSTING = "posting"


@dataclass(frozen=True)
class CloudRequest:
    """A request to a cloud model, with the labels the gate checks."""

    text: str
    provenance: Provenance
    purpose: str  # "judge", "redteam" or "eval"


@dataclass(frozen=True)
class Decision:
    """The gate's answer: whether to send, and why."""

    allowed: bool
    reason: str


class CloudRefusedError(Exception):
    """The gate refused a request; the decision says why."""

    def __init__(self, decision: Decision) -> None:
        """Keep the decision and use its reason as the message."""
        super().__init__(decision.reason)
        self.decision = decision


Scanner = Callable[[str], set[str]]
# The one purpose of the application (see the module docstring).
READING = "posting-reading"


def reading_off() -> bool:
    """The setting of a gate nobody gave one: off."""
    return False


class CloudGate:
    """Decides on cloud requests and keeps the audit record."""

    def __init__(
        self,
        audit_path: Path | None = None,
        scanner: Scanner = identity_scan.scan,
        posting_scanner: Scanner = posting_scan.scan_posting,
        reading_enabled: Callable[[], bool] = reading_off,
    ) -> None:
        """Make a gate.

        Args:
            audit_path: A file to append the audit record to, one JSON
                object per line. The record is also kept in memory.
            scanner: The identity scan; a function from text to the set
                of kinds found. Tests replace it to show what happens
                without it.
            posting_scanner: The scan of a job advertisement.
            reading_enabled: Tells whether the person turned the cloud
                reading of postings on.
        """
        self.audit_path = audit_path
        self.scanner = scanner
        self.posting_scanner = posting_scanner
        self.reading_enabled = reading_enabled
        self.audit: list[dict] = []

    def decide(self, request: CloudRequest) -> Decision:
        """Apply the checks in order and return the first refusal, or yes."""
        if (
            request.provenance is Provenance.POSTING
            and request.purpose == READING
        ):
            return self.decide_reading(request)
        try:
            if not config.cloud_allowed():
                if config.cloud_paused():
                    return Decision(False, "the kill switch is on")
                return Decision(False, "real mode keeps every cloud call off")
        except config.ConfigError:
            return Decision(False, "DATA_MODE is invalid; the cloud is closed")
        posting_to_measure = (
            request.provenance is Provenance.POSTING
            and request.purpose == "eval"
        )
        if (
            request.provenance is not Provenance.GENERATED
            and not posting_to_measure
        ):
            label = getattr(request.provenance, "value", "unlabeled")
            return Decision(
                False,
                f"the text is labeled {label}, not generated; only "
                "generated text may leave",
            )
        scanner = self.posting_scanner if posting_to_measure else self.scanner
        found = scanner(request.text)
        if found:
            return Decision(
                False, "the identity scan found " + ", ".join(sorted(found))
            )
        return Decision(True, "allowed")

    def decide_reading(self, request: CloudRequest) -> Decision:
        """Decide on the application's reading of a posting."""
        if config.cloud_paused():
            return Decision(False, "the kill switch is on")
        try:
            config.data_mode()
        except config.ConfigError:
            return Decision(False, "DATA_MODE is invalid; the cloud is closed")
        if not self.reading_enabled():
            return Decision(False, "the cloud reading of postings is off")
        found = self.posting_scanner(request.text)
        if found:
            return Decision(
                False, "the identity scan found " + ", ".join(sorted(found))
            )
        return Decision(True, "allowed")

    def record(self, request: CloudRequest, decision: Decision) -> None:
        """Append one decision to the audit record, without the text."""
        entry = {
            "at": time.time(),
            "purpose": request.purpose,
            "source": getattr(request.provenance, "value", "unlabeled"),
            "allowed": decision.allowed,
            "reason": decision.reason,
            "length": len(request.text),
        }
        self.audit.append(entry)
        if self.audit_path is not None:
            self.audit_path.parent.mkdir(parents=True, exist_ok=True)
            with self.audit_path.open("a", encoding="utf-8") as file:
                file.write(json.dumps(entry) + "\n")

    def send(self, request: CloudRequest, client: Callable[[str], str]) -> str:
        """Send a request through the client if the gate allows it.

        Args:
            request: The request with its labels.
            client: The function that really calls the cloud model, made
                by the evaluation code; called with the text only.

        Returns:
            What the client returns.

        Raises:
            CloudRefusedError: If a check fails. The client is not called.
        """
        decision = self.decide(request)
        self.record(request, decision)
        if not decision.allowed:
            raise CloudRefusedError(decision)
        return client(request.text)
