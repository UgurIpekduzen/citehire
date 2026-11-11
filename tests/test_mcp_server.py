import ast
import asyncio
import os
import signal
import sys
from pathlib import Path

import pytest
from fastmcp import Client
from fastmcp.client import StdioTransport
from fastmcp.exceptions import ToolError

from src.mcp_server.server import build_server
from src.tools.toolbox import Toolbox
from src.tools.workspace import Workspace
from tests.test_tools import CVS, POSTING, FakeExtractor, FakeJudge

ROOT = Path(__file__).parent.parent
TOOLS = {
    "list_candidates",
    "get_requirements",
    "get_cv",
    "judge_candidate",
    "rank_candidates",
}


def make_server():
    workspace = Workspace({"P-1": POSTING}, dict(CVS))
    return build_server(
        workspace, Toolbox(workspace, FakeExtractor(), FakeJudge())
    )


async def call(name: str, arguments: dict | None = None):
    async with Client(make_server()) as client:
        return await client.call_tool(name, arguments or {})


async def listed_tools() -> list:
    async with Client(make_server()) as client:
        return await client.list_tools()


def test_the_server_offers_exactly_the_five_tools() -> None:
    assert {tool.name for tool in asyncio.run(listed_tools())} == TOOLS


def test_a_tool_can_be_called_through_the_client() -> None:
    assert asyncio.run(call("list_candidates")).data == ["C-1", "C-2", "C-3"]
    ranked = asyncio.run(call("rank_candidates", {"posting_id": "P-1"}))
    assert ranked.structured_content["ranking"][0]["pseudonym"] == "C-2"


def test_an_unknown_id_reaches_the_client_as_a_clear_error() -> None:
    with pytest.raises(ToolError, match="unknown posting id: P-9"):
        asyncio.run(call("get_requirements", {"posting_id": "P-9"}))


def test_every_tool_and_argument_is_described_and_has_an_output_shape() -> (
    None
):
    for tool in asyncio.run(listed_tools()):
        text = tool.description or ""
        assert len(text) > 80, tool.name
        for name, argument in tool.input_schema["properties"].items():
            assert argument.get("description"), (tool.name, name)
        assert tool.output_schema, tool.name


def running(marker: str) -> bool:
    """Tell whether a process whose command line holds marker is alive."""
    for entry in Path("/proc").glob("[0-9]*/cmdline"):
        try:
            if marker in entry.read_bytes().decode(errors="ignore"):
                return True
        except OSError:
            continue
    return False


async def stdio_session(path: Path) -> tuple[list[str], bool]:
    """Use the real server over stdio; say whether it ran meanwhile."""
    transport = StdioTransport(
        command=sys.executable,
        args=["-m", "src.mcp_server", "--workspace", str(path)],
        cwd=str(ROOT),
        env={**os.environ, "PYTHONPATH": str(ROOT)},
        keep_alive=False,
    )
    async with Client(transport) as client:
        names = [tool.name for tool in await client.list_tools()]
        answer = await client.call_tool("get_cv", {"pseudonym": "C-1"})
        assert answer.structured_content["content"] == CVS["C-1"]
        return names, running(path.name)


def kill_server(marker: str) -> None:
    """Kill the server process whose command line holds marker."""
    for entry in Path("/proc").glob("[0-9]*/cmdline"):
        try:
            if marker in entry.read_bytes().decode(errors="ignore"):
                os.kill(int(entry.parent.name), signal.SIGKILL)
        except OSError:
            continue


async def call_after_kill(path: Path) -> str:
    """Kill the server in the middle of a session; return what the next
    call reports."""
    transport = StdioTransport(
        command=sys.executable,
        args=["-m", "src.mcp_server", "--workspace", str(path)],
        cwd=str(ROOT),
        env={**os.environ, "PYTHONPATH": str(ROOT)},
        keep_alive=False,
    )
    async with Client(transport) as client:
        await client.list_tools()
        kill_server(path.name)
        try:
            await asyncio.wait_for(client.call_tool("list_candidates"), 30)
        except Exception as error:  # the type is the library's business
            return type(error).__name__
    return "no error"


@pytest.mark.skipif(not Path("/proc").exists(), reason="needs /proc")
def test_a_killed_server_is_reported_to_the_client_not_waited_for(
    tmp_path: Path,
) -> None:
    path = tmp_path / "workspace-marker-9c1d.json"
    Workspace({"P-1": POSTING}, dict(CVS)).write(path)
    reported = asyncio.run(call_after_kill(path))
    assert reported not in ("no error", "TimeoutError")


@pytest.mark.skipif(not Path("/proc").exists(), reason="needs /proc")
def test_the_real_server_runs_as_a_process_and_ends_with_the_client(
    tmp_path: Path,
) -> None:
    path = tmp_path / "workspace-marker-7f3a.json"
    Workspace({"P-1": POSTING}, dict(CVS)).write(path)
    names, alive = asyncio.run(stdio_session(path))
    assert set(names) == TOOLS and alive
    assert not running(path.name)


def test_the_server_refuses_to_start_without_a_valid_workspace(
    tmp_path: Path,
) -> None:
    from src.mcp_server import __main__ as entry

    assert entry.main(["--workspace", str(tmp_path / "none.json")]) == 2


def imported_modules(path: Path) -> set[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"))
    found: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            found.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            found.add(node.module)
            found.update(f"{node.module}.{a.name}" for a in node.names)
    return found


def test_tools_and_server_never_import_the_identity_code() -> None:
    forbidden = ("src.identity", "sqlcipher3", "src.guardrails.cloud_gate")
    for package in ("src/tools", "src/mcp_server"):
        for path in (ROOT / package).glob("*.py"):
            for module in imported_modules(path):
                assert not module.startswith(forbidden), (path.name, module)
