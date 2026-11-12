import ast
from pathlib import Path

import pytest

import config
from eval.fallback import Fallback, render
from src.guardrails import profile
from src.guardrails.cloud_gate import (
    CloudGate,
    CloudRefusedError,
    Provenance,
)
from src.knowledge import ollama

CLEAN = {"content": "Built data pipelines in Python.", "question": "Skills?"}
SRC = Path(__file__).resolve().parent.parent / "src"


class Spy:
    """A model stand-in that records the texts it was asked."""

    def __init__(self, answer: str = "ok", error: Exception | None = None):
        self.answer = answer
        self.error = error
        self.calls: list[str] = []

    def __call__(self, text: str) -> str:
        self.calls.append(text)
        if self.error is not None:
            raise self.error
        return self.answer


def down() -> Spy:
    return Spy(error=ollama.OllamaError("the model server did not answer"))


@pytest.fixture
def demo(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DATA_MODE", "demo")
    monkeypatch.delenv(config.CLOUD_PAUSED_VARIABLE, raising=False)


def make(local: Spy, cloud: Spy) -> Fallback:
    return Fallback(local, cloud, CloudGate(), profile.load("kvkk"))


def test_the_local_answer_is_used_when_the_server_works(demo: None) -> None:
    local, cloud = Spy("local"), Spy("cloud")
    answer = make(local, cloud).ask(CLEAN, Provenance.GENERATED, "eval")
    assert (answer.text, answer.source) == ("local", "local")
    assert cloud.calls == []


def test_an_outage_falls_back_on_synthetic_data(demo: None) -> None:
    cloud = Spy("cloud")
    answer = make(down(), cloud).ask(CLEAN, Provenance.GENERATED, "eval")
    assert (answer.text, answer.source) == ("cloud", "cloud")
    assert cloud.calls == [render(CLEAN)]


def test_real_mode_keeps_the_fallback_off(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("DATA_MODE", "real")
    cloud = Spy()
    with pytest.raises(CloudRefusedError):
        make(down(), cloud).ask(CLEAN, Provenance.GENERATED, "eval")
    assert cloud.calls == []


def test_the_kill_switch_keeps_the_fallback_off(
    demo: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv(config.CLOUD_PAUSED_VARIABLE, "1")
    cloud = Spy()
    with pytest.raises(CloudRefusedError):
        make(down(), cloud).ask(CLEAN, Provenance.GENERATED, "eval")
    assert cloud.calls == []


def test_kaggle_text_never_falls_back(demo: None) -> None:
    cloud = Spy()
    with pytest.raises(CloudRefusedError):
        make(down(), cloud).ask(CLEAN, Provenance.KAGGLE, "eval")
    assert cloud.calls == []


@pytest.mark.parametrize(
    "text",
    ["Write to anna.k@example.com", "Call +44 20 7946 0958 today"],
)
def test_the_identity_scan_cannot_be_skipped(demo: None, text: str) -> None:
    cloud = Spy()
    payload = {"content": text}
    with pytest.raises(CloudRefusedError, match="identity scan"):
        make(down(), cloud).ask(payload, Provenance.GENERATED, "eval")
    assert cloud.calls == []


def test_a_field_outside_the_profile_list_stops_the_request(
    demo: None,
) -> None:
    cloud = Spy()
    payload = {"content": "text", "salary": "high"}
    with pytest.raises(profile.FieldNotAllowedError) as caught:
        make(down(), cloud).ask(payload, Provenance.GENERATED, "eval")
    assert "salary" in str(caught.value) and "high" not in str(caught.value)
    assert cloud.calls == []


@pytest.mark.parametrize(
    "error",
    [ollama.PromptTooLongError("long"), ollama.TruncatedPromptError("cut")],
)
def test_a_long_or_cut_prompt_is_not_an_outage(
    demo: None, error: Exception
) -> None:
    cloud = Spy()
    with pytest.raises(type(error)):
        make(Spy(error=error), cloud).ask(CLEAN, Provenance.GENERATED, "eval")
    assert cloud.calls == []


def test_every_fallback_decision_is_audited(
    demo: None, tmp_path: Path
) -> None:
    gate = CloudGate(audit_path=tmp_path / "audit.jsonl")
    Fallback(down(), Spy(), gate, profile.load("kvkk")).ask(
        CLEAN, Provenance.GENERATED, "eval"
    )
    assert [e["allowed"] for e in gate.audit] == [True]
    assert CLEAN["content"] not in str(gate.audit)


def test_the_fallback_has_no_scanner_argument() -> None:
    tree = ast.parse(
        (Path(__file__).parent.parent / "eval" / "fallback.py").read_text()
    )
    names = {
        a.arg
        for n in ast.walk(tree)
        if isinstance(n, ast.arguments)
        for a in n.args
    }
    assert "scanner" not in names


def test_the_application_does_not_import_the_fallback() -> None:
    for path in SRC.rglob("*.py"):
        text = path.read_text(encoding="utf-8")
        assert "eval.fallback" not in text, path
