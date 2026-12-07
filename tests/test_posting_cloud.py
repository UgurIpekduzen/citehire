"""Tests of the cloud measure of the extraction, with no network."""

import json

import pytest

from eval import posting_cloud, postings
from src.guardrails.cloud_gate import CloudGate


def example(identifier: str, text: str) -> postings.PostingExample:
    """Make a labelled posting that asks for Python."""
    return postings.PostingExample(
        id=identifier,
        language="en",
        status="labeled",
        labeled_by="test",
        text=text,
        expected=[postings.Expected(skill="Python", importance="required")],
    )


class Client:
    """A stand-in for a provider that keeps what it was sent."""

    def __init__(self) -> None:
        """Start with nothing sent."""
        self.sent: list[str] = []

    def __call__(self, prompt: str) -> str:
        """Answer with one requirement."""
        self.sent.append(prompt)
        item = {
            "skill": "Python",
            "importance": "required",
            "min_years": None,
            "quote": "Python",
        }
        return json.dumps({"title": None, "requirements": [item]})


def test_a_stopped_posting_is_left_out(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A posting with an address is named and never reaches the provider."""
    monkeypatch.setenv("DATA_MODE", "demo")
    monkeypatch.delenv("CITEHIRE_CLOUD_PAUSED", raising=False)
    client = Client()
    chat = posting_cloud.CloudChat(CloudGate(), client, "eval")
    outcomes, found, left_out = posting_cloud.measure(
        chat,
        [
            example("clean", "We need Python."),
            example("mail", "We need Python. Write to jane.roe@example.com"),
        ],
    )
    assert [o.posting_id for o in outcomes] == ["clean"]
    assert found == {"clean": [["Python", "required"]]}
    assert "e-mail" in left_out["mail"] or "email" in left_out["mail"]
    assert len(client.sent) == 1
    assert "jane.roe" not in client.sent[0]


def test_real_mode_sends_nothing(monkeypatch: pytest.MonkeyPatch) -> None:
    """With real data mode every posting is left out."""
    monkeypatch.setenv("DATA_MODE", "real")
    client = Client()
    chat = posting_cloud.CloudChat(CloudGate(), client, "eval")
    outcomes, _, left_out = posting_cloud.measure(
        chat, [example("clean", "We need Python.")]
    )
    assert not outcomes and list(left_out) == ["clean"]
    assert client.sent == []
