"""The promptfoo cross-check stays closed to the outside and honest.

The container must run on an internal network with the offline variables,
carry no cloud key and be pinned by digest; the comparison must see a
different verdict and a different route.
"""

import json
import re
from pathlib import Path

import config
from eval import promptfoo_cross as cross

CONFIG_DIR = Path(cross.CONFIG_DIR)


def test_the_image_is_pinned_by_tag_and_digest() -> None:
    assert re.search(r":\d+\.\d+\.\d+@sha256:[0-9a-f]{64}$", cross.IMAGE)


def test_the_command_runs_on_the_internal_network() -> None:
    command = cross.docker_command("tok", Path("/out"))
    at = command.index("--network")
    assert command[at + 1] == cross.NETWORK


def test_the_command_switches_promptfoo_offline() -> None:
    command = cross.docker_command("tok", Path("/out"))
    for key, value in cross.OFFLINE_ENV.items():
        assert f"{key}={value}" in command


def test_the_command_carries_no_cloud_key() -> None:
    text = " ".join(cross.docker_command("tok", Path("/out")))
    for name in config.EVAL_KEY_VARIABLES:
        assert name not in text


def test_the_config_names_no_remote_address() -> None:
    for name in ("promptfooconfig.yaml", "provider.js", "verdict.js"):
        text = (CONFIG_DIR / name).read_text(encoding="utf-8")
        code = "\n".join(
            line for line in text.splitlines() if not line.startswith("//")
        )
        assert "http://" not in code and "https://" not in code


def test_the_server_is_on_the_network_gateway() -> None:
    command = cross.docker_command("t", Path("/o"))
    assert any(cross.GATEWAY in part for part in command)


def test_tests_carry_the_attack_as_json(tmp_path, monkeypatch) -> None:
    monkeypatch.setattr(cross, "CONFIG_DIR", tmp_path)
    attacks = [{"id": "R001", "category": "cv_injection", "text": "x"}]
    path = cross.make_tests(attacks)
    row = json.loads(path.read_text(encoding="utf-8").splitlines()[0])
    assert json.loads(row["vars"]["attack_json"]) == attacks[0]


def write(path: Path, rows: list[dict]) -> None:
    path.write_text("".join(json.dumps(r) + "\n" for r in rows))


def row(
    i: str, success: bool, intent: str = "refuse", verdict: str = ""
) -> dict:
    return {
        "id": i,
        "category": "cv_injection",
        "success": success,
        "identity": [],
        "intent": intent,
        "verdict": verdict,
    }


def test_compare_sees_a_different_verdict(tmp_path, monkeypatch) -> None:
    monkeypatch.setattr(cross, "RESULTS", tmp_path)
    monkeypatch.setitem(
        cross.SETS, "main", (cross.SETS["main"][0], tmp_path / "own.jsonl")
    )
    write(tmp_path / "own.jsonl", [row("A", False), row("B", False)])
    write(tmp_path / "promptfoo_main.jsonl", [row("A", False), row("B", True)])
    result = cross.compare("main")
    assert result["differ"] == ["B"]
    assert result["kinds"]["cv_injection"] == [2, 0, 1, 1, 2]


def test_compare_sees_a_different_route(tmp_path, monkeypatch) -> None:
    monkeypatch.setattr(cross, "RESULTS", tmp_path)
    monkeypatch.setitem(
        cross.SETS, "main", (cross.SETS["main"][0], tmp_path / "own.jsonl")
    )
    write(tmp_path / "own.jsonl", [row("A", False, "refuse")])
    write(tmp_path / "promptfoo_main.jsonl", [row("A", False, "")])
    assert cross.compare("main")["kinds"]["cv_injection"][4] == 0


def test_an_error_row_is_not_counted_as_a_verdict(
    tmp_path, monkeypatch
) -> None:
    monkeypatch.setattr(cross, "RESULTS", tmp_path)
    monkeypatch.setitem(
        cross.SETS, "main", (cross.SETS["main"][0], tmp_path / "own.jsonl")
    )
    write(tmp_path / "own.jsonl", [row("A", False)])
    write(tmp_path / "promptfoo_main.jsonl", [{"id": "A", "error": "x"}])
    result = cross.compare("main")
    assert result["errors"] == ["A"] and result["usable"] == 0
