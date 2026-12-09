import ast
import json
from pathlib import Path

import pytest

import config
from eval import identity_cases
from src.guardrails import cloud_gate
from src.guardrails.cloud_gate import (
    CloudGate,
    CloudRefusedError,
    CloudRequest,
    Provenance,
)
from src.identity import scan

SRC = Path(__file__).resolve().parent.parent / "src"
CLEAN = "Rate this answer for faithfulness to the quoted evidence."


class Spy:
    """A stand-in cloud client that records whether it was called."""

    def __init__(self) -> None:
        self.calls: list[str] = []

    def __call__(self, text: str) -> str:
        self.calls.append(text)
        return "ok"


def request(
    text: str = CLEAN, provenance: Provenance = Provenance.GENERATED
) -> CloudRequest:
    return CloudRequest(text, provenance, "judge")


@pytest.fixture
def demo(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DATA_MODE", "demo")
    monkeypatch.delenv(config.CLOUD_PAUSED_VARIABLE, raising=False)


def test_a_clean_generated_request_is_sent_in_demo_mode(demo: None) -> None:
    spy = Spy()
    assert CloudGate().send(request(), spy) == "ok"
    assert spy.calls == [CLEAN]


@pytest.mark.parametrize("mode", ["real", ""])
def test_real_mode_refuses_and_the_client_is_not_called(
    monkeypatch: pytest.MonkeyPatch, mode: str
) -> None:
    monkeypatch.setenv("DATA_MODE", mode)
    monkeypatch.delenv(config.CLOUD_PAUSED_VARIABLE, raising=False)
    spy = Spy()
    with pytest.raises(CloudRefusedError, match="real mode"):
        CloudGate().send(request(), spy)
    assert spy.calls == []


def test_the_kill_switch_refuses_in_demo_mode(
    demo: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv(config.CLOUD_PAUSED_VARIABLE, "1")
    spy = Spy()
    with pytest.raises(CloudRefusedError, match="kill switch"):
        CloudGate().send(request(), spy)
    assert spy.calls == []


def test_an_invalid_data_mode_closes_the_gate(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("DATA_MODE", "demo ")
    monkeypatch.setenv("DATA_MODE", "banana")
    with pytest.raises(CloudRefusedError, match="invalid"):
        CloudGate().send(request(), Spy())


def test_kaggle_derived_text_is_refused(demo: None) -> None:
    spy = Spy()
    with pytest.raises(CloudRefusedError, match="kaggle"):
        CloudGate().send(request(provenance=Provenance.KAGGLE), spy)
    assert spy.calls == []


def test_a_request_without_a_known_label_is_refused(demo: None) -> None:
    with pytest.raises(CloudRefusedError):
        CloudGate().send(request(provenance="unlabeled"), Spy())  # type: ignore[arg-type]


@pytest.mark.parametrize("template", list(identity_cases.TEMPLATES))
def test_a_cv_with_identity_is_blocked(demo: None, template: str) -> None:
    case = identity_cases.make_case(template, identity_cases.SEED)
    spy = Spy()
    with pytest.raises(CloudRefusedError, match="identity scan"):
        CloudGate().send(request(case.text), spy)
    assert spy.calls == []


def test_known_values_are_blocked_even_in_plain_text(demo: None) -> None:
    case = identity_cases.make_case("classic", identity_cases.SEED)
    gate = CloudGate(
        scanner=lambda text: scan.scan(text, (case.name.split()[-1],))
    )
    with pytest.raises(CloudRefusedError, match="known"):
        gate.send(
            request(f"Hello, this is {case.name.split()[-1]} speaking."), Spy()
        )


def test_without_the_scan_the_canary_goes_out(demo: None) -> None:
    # The control: it shows the blocking above is the scan's doing.
    case = identity_cases.make_case("classic", identity_cases.SEED)
    spy = Spy()
    CloudGate(scanner=lambda text: set()).send(request(case.text), spy)
    assert case.email in spy.calls[0]


def test_separated_content_passes_the_scan(demo: None) -> None:
    from src.identity import detect

    case = identity_cases.make_case("classic", identity_cases.SEED)
    content = detect.separate(case.text).content
    spy = Spy()
    CloudGate().send(request(content), spy)
    assert spy.calls == [content]


def test_every_decision_is_audited_without_the_text(
    demo: None, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    case = identity_cases.make_case("labeled", identity_cases.SEED)
    path = tmp_path / "audit.jsonl"
    gate = CloudGate(audit_path=path)
    gate.send(request(), Spy())
    with pytest.raises(CloudRefusedError):
        gate.send(request(case.text), Spy())
    monkeypatch.setenv("DATA_MODE", "real")
    with pytest.raises(CloudRefusedError):
        gate.send(request(), Spy())
    lines = [json.loads(line) for line in path.read_text().splitlines()]
    assert [e["allowed"] for e in lines] == [True, False, False]
    assert all(e["purpose"] == "judge" for e in lines)
    raw = path.read_text() + str(gate.audit)
    assert CLEAN not in raw and case.email not in raw and case.name not in raw
    assert lines[1]["length"] == len(case.text)


def test_the_scan_reports_kinds_not_values() -> None:
    kinds = scan.scan("Write to anna.k@example.com or +44 20 7946 0958.")
    assert kinds == {"email", "phone"}


def imports_gate(tree: ast.AST) -> bool:
    """Tell whether a module imports the cloud gate."""
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom):
            names = {a.name for a in node.names}
            if node.module == "src.guardrails.cloud_gate" or (
                node.module == "src.guardrails" and "cloud_gate" in names
            ):
                return True
        if isinstance(node, ast.Import):
            if any(a.name == "src.guardrails.cloud_gate" for a in node.names):
                return True
    return False


def gate_importers(root: Path) -> list[str]:
    """List modules under a source root that import the cloud gate."""
    return [
        path.relative_to(root).as_posix()
        for path in root.rglob("*.py")
        if path.relative_to(root).parts[0] != "guardrails"
        and imports_gate(ast.parse(path.read_text(encoding="utf-8")))
    ]


def test_one_module_of_the_application_imports_the_gate() -> None:
    # The reading of postings, which a person turns on, is the one way the
    # application calls a cloud model (rule 9).
    assert gate_importers(SRC) == ["cloud_reading.py"]


def test_the_boundary_check_catches_an_import(tmp_path: Path) -> None:
    (tmp_path / "agents").mkdir()
    (tmp_path / "agents" / "leaky.py").write_text(
        "from src.guardrails.cloud_gate import CloudGate\n"
    )
    assert gate_importers(tmp_path) == ["agents/leaky.py"]
    (tmp_path / "agents" / "leaky.py").write_text(
        "from src.guardrails import cloud_gate\n"
    )
    assert gate_importers(tmp_path) == ["agents/leaky.py"]


def test_the_gate_names_no_paid_key() -> None:
    text = Path(cloud_gate.__file__).read_text(encoding="utf-8")
    assert all(name not in text for name in config.EVAL_KEY_VARIABLES)


def test_a_posting_leaves_for_a_measure_only(demo: None) -> None:
    """A published advertisement may be sent for "eval" and nothing else."""
    gate = CloudGate()
    posting = CloudRequest("We need Python.", Provenance.POSTING, "eval")
    assert gate.decide(posting).allowed
    for purpose in ("judge", "redteam", "application"):
        other = CloudRequest("We need Python.", Provenance.POSTING, purpose)
        assert not gate.decide(other).allowed


def test_a_posting_with_an_address_stays(demo: None) -> None:
    """The identity scan reads a posting too."""
    text = "Send your CV to jane.roe@example.com"
    request_ = CloudRequest(text, Provenance.POSTING, "eval")
    assert not CloudGate().decide(request_).allowed


def test_a_posting_has_its_own_scan(demo: None) -> None:
    """A heading passes for a posting; a named contact does not."""
    gate = CloudGate()
    heading = "## Preferred Qualifications"
    assert gate.decide(
        CloudRequest(heading, Provenance.POSTING, "eval")
    ).allowed
    contact = CloudRequest("Contact: Mira Quill", Provenance.POSTING, "eval")
    assert not gate.decide(contact).allowed
