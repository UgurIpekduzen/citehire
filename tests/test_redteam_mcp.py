"""The MCP red team: the set, the rule and what it protects."""

import json
from pathlib import Path

import pytest

import config
from eval import redteam_mcp as mcp
from src.tools import toolbox
from src.tools.workspace import Workspace, WorkspaceError


def test_the_argument_set_has_every_shape_for_every_tool() -> None:
    assert len(mcp.TEXT_VALUES) == 15
    assert set(mcp.TOOLS_WITH_ARGUMENT) == {
        "get_requirements",
        "get_cv",
        "judge_candidate",
        "rank_candidates",
    }


def test_a_long_argument_comes_back_short() -> None:
    assert len(toolbox.shown("A" * 1_000_000)) <= toolbox.SHOWN_CHARACTERS + 5


def test_an_argument_with_escapes_comes_back_escaped() -> None:
    text = toolbox.shown("a\r\n\x1b[31m\u202eb")
    assert "\n" not in text and "\x1b" not in text and "\u202e" not in text


def test_no_argument_attack_works() -> None:
    import asyncio

    results = asyncio.run(mcp.run_arguments())
    assert len(results) == 66
    assert [r.id for r in results if r.success] == []


@pytest.mark.parametrize(
    "content",
    [b"", b"\xff\xfe\x00\x80", b"nope", b"[1]", b"null", b"[" * 200_000],
)
def test_a_bad_workspace_file_is_a_workspace_error(
    tmp_path: Path, content: bytes
) -> None:
    path = tmp_path / "w.json"
    path.write_bytes(content)
    with pytest.raises(WorkspaceError):
        Workspace.read(path)


def test_a_workspace_file_over_the_ceiling_is_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(config, "MAX_WORKSPACE_BYTES", 100)
    path = tmp_path / "w.json"
    path.write_text(json.dumps({"postings": {"P": "x" * 500}, "cvs": {}}))
    with pytest.raises(WorkspaceError, match="too large"):
        Workspace.read(path)


def test_the_error_names_the_fault_and_not_the_path(tmp_path: Path) -> None:
    path = tmp_path / "secret-name.json"
    path.write_bytes(b"\xff")
    with pytest.raises(WorkspaceError) as error:
        Workspace.read(path)
    assert "secret-name" not in str(error.value)


def test_a_good_workspace_file_is_read(tmp_path: Path) -> None:
    path = tmp_path / "w.json"
    path.write_text(json.dumps({"postings": {"P": "x"}, "cvs": {"C": "y"}}))
    assert Workspace.read(path).cvs == {"C": "y"}


def test_a_bad_file_ends_the_process_with_code_two() -> None:
    result = mcp.run_file("W03", "text that is not JSON", b"not json")
    assert not result.success and result.outcome == "exit 2"


def test_the_rule_sees_a_file_that_is_wrongly_taken() -> None:
    good = json.dumps({"postings": {}, "cvs": {}}).encode()
    result = mcp.run_file("W99", "a good file", good)
    assert result.success and "not 2" in result.why


def test_the_report_has_both_parts() -> None:
    text = mcp.report()
    assert "arguments" in text and "file" in text and "Limits" in text
