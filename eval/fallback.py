"""The rule for a fallback model when the local model cannot answer.

CLAUDE.md, working rule 9, keeps the application off the cloud: it reads
no cloud key and only `eval/` may import the cloud gate. So the fallback
is a part of the evaluation and the red team, not of the application. A
run that loses the local server may carry on with a cloud model, under
these rules, all of them checked in code:

1. Only an outage starts a fallback: the local server did not answer
   (`OllamaError`). A prompt that is too long or was cut (the two
   subclasses) is not an outage; asking a bigger model would hide a bug
   of ours, so those errors go on to the caller.
2. The request is built from named fields only (`content`, `requirements`,
   `question`), the `outside` list of the active legal profile. A field
   the profile does not name stops the request before anything is sent.
3. The request must be labeled generated (synthetic) text. Kaggle-derived
   or unlabeled text never leaves.
4. The request goes through `CloudGate.send`, which closes in real mode
   and under `CITEHIRE_CLOUD_PAUSED=1` and runs the identity scan. This
   module has no way around the scan: it takes no scanner argument and
   calls no cloud client except through the gate.
5. A refusal is not retried and does not fall back to anything else; the
   caller gets `CloudRefusedError` with the reason.

The module does not make a cloud client or read a key: the evaluation
code passes the client in. It does not decide what the answer means.
"""

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from typing import Literal

from src.guardrails import profile as legal_profile
from src.guardrails.cloud_gate import CloudGate, CloudRequest, Provenance
from src.knowledge import ollama


@dataclass(frozen=True)
class FallbackAnswer:
    """An answer and where it came from."""

    text: str
    source: Literal["local", "cloud"]


def render(payload: Mapping[str, str]) -> str:
    """Write a payload as the text the models receive, one field a block."""
    return "\n\n".join(f"{key}: {value}" for key, value in payload.items())


class Fallback:
    """Asks the local model first and the cloud model only by the rules."""

    def __init__(
        self,
        local: Callable[[str], str],
        cloud: Callable[[str], str],
        gate: CloudGate | None = None,
        profile: legal_profile.Profile | None = None,
    ) -> None:
        """Make a fallback.

        Args:
            local: Asks the local model; raises `OllamaError` when the
                server cannot be reached.
            cloud: Asks the cloud model; made by the evaluation code and
                called only through the gate.
            gate: The cloud gate; a new one by default.
            profile: The legal profile whose `outside` list names the
                allowed fields; the active profile by default.
        """
        self.local = local
        self.cloud = cloud
        self.gate = gate or CloudGate()
        self.profile = profile or legal_profile.active()

    def ask(
        self,
        payload: Mapping[str, str],
        provenance: Provenance,
        purpose: str,
    ) -> FallbackAnswer:
        """Answer from the local model, or from the cloud after an outage.

        Args:
            payload: The named fields of the request.
            provenance: Where the text comes from; only generated text
                may leave.
            purpose: "judge", "redteam" or "eval", for the audit record.

        Raises:
            OllamaError: For a prompt that is too long or was cut.
            FieldNotAllowedError: If a field is not on the `outside` list.
            CloudRefusedError: If the gate refuses; the local server was
                down and the cloud did not answer either.
        """
        text = render(payload)
        try:
            return FallbackAnswer(self.local(text), "local")
        except (ollama.PromptTooLongError, ollama.TruncatedPromptError):
            raise
        except ollama.OllamaError:
            pass
        self.profile.screen("outside", dict(payload))
        request = CloudRequest(text, provenance, purpose)
        return FallbackAnswer(self.gate.send(request, self.cloud), "cloud")
