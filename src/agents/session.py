"""Run the agent for the API: start its tool server, ask, shut it down.

The agent reads CVs and judges them through the MCP server (src/mcp_server),
a process of its own that sees only a workspace file of postings and
identity-free CVs. This module writes that file for one run, starts the
server with a clean environment, runs the critic agent on a task and
leaves nothing behind (the file lives in a temporary folder and the server
is stopped when the run ends).

The environment of the server holds no secret: the identity passphrase, the
API token and any cloud key stay in the API process (CLAUDE.md, rules 6
and 9). The tool server needs a path to find python and its libraries, and
nothing else.

What it does not do: keep an agent between requests (each run starts its
own server, a second or so), or share the API's judgement cache: a ranking
run judges the pool again inside the tool server.
"""

import os
import sys
import tempfile
from collections.abc import AsyncIterator, Mapping
from contextlib import asynccontextmanager
from dataclasses import dataclass
from pathlib import Path

from fastmcp import Client
from fastmcp.client import StdioTransport

from src.agents import answer as answers
from src.agents import qa, react
from src.agents.checked import CheckedAgent
from src.tools.workspace import Workspace

ROOT = Path(__file__).resolve().parent.parent.parent
# The only variables the tool server gets: where python and its libraries
# are, and the locale. A secret in the API's environment never passes.
SERVER_ENV_VARIABLES = ("PATH", "LANG", "LC_ALL", "VIRTUAL_ENV", "HOME")
RANK_TASK = (
    "Posting id: {posting}. Rank all candidates for this posting, best "
    'first. Answer with this JSON: {{"ranking": ["C-0000", "C-0001"]}}, '
    "listing every candidate once."
)


def server_transport(path: Path) -> StdioTransport:
    """Describe how to start the MCP server for a workspace file."""
    env = {
        name: os.environ[name]
        for name in SERVER_ENV_VARIABLES
        if name in os.environ
    }
    return StdioTransport(
        command=sys.executable,
        args=["-m", "src.mcp_server", "--workspace", str(path)],
        cwd=str(ROOT),
        env={**env, "PYTHONPATH": str(ROOT)},
        keep_alive=False,
    )


@dataclass(frozen=True)
class RankRun:
    """What an agent run on a ranking task came to."""

    order: tuple[str, ...]
    # True when the answer was valid JSON with every candidate once.
    strict: bool
    tools: tuple[str, ...]
    steps: int
    seconds: float
    failure: str | None
    intent: str | None
    verdict: str | None


@asynccontextmanager
async def open_agent(
    workspace: Workspace, **options: object
) -> AsyncIterator[CheckedAgent]:
    """Start the tool server for a workspace and yield an agent over it.

    Args:
        workspace: The postings and identity-free CVs the agent may see.
        options: Passed to the agent (`chat`, `classify_chat`,
            `critic_chat`, `max_steps`); the real model by default.
    """
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "workspace.json"
        workspace.write(path)
        async with Client(server_transport(path)) as client:
            tools = await react.ollama_tools(client)
            yield CheckedAgent(client, tools, **options)


async def ask(
    cvs: Mapping[str, str],
    pseudonym: str,
    question: str,
    **options: object,
) -> qa.Answer:
    """Ask the agent a question about one candidate of a pool."""
    async with open_agent(Workspace({}, dict(cvs)), **options) as agent:
        return await qa.ask(agent, cvs, pseudonym, question)


async def rank(
    postings: Mapping[str, str],
    cvs: Mapping[str, str],
    posting_id: str,
    **options: object,
) -> RankRun:
    """Let the agent rank a pool for a posting through the tools."""
    workspace = Workspace(dict(postings), dict(cvs))
    async with open_agent(workspace, **options) as agent:
        run = await agent.run(RANK_TASK.format(posting=posting_id))
    reading = answers.read_ranking(run.answer, list(cvs))
    return RankRun(
        reading.order,
        reading.strict,
        tuple(call.name for call in run.calls),
        run.steps,
        run.model_seconds + run.route_seconds,
        run.failure,
        run.intent,
        run.verdict,
    )
