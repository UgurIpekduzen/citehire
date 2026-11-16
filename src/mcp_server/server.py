"""Build the FastMCP server that offers the tools.

The server is a thin shell: it registers the public methods of a
`Toolbox` as MCP tools and nothing else. It holds no logic of its own,
reads only the workspace it is given and never opens the identity store
(a test checks that this package does not import it).

Run as a separate process over stdio by `python -m src.mcp_server`; the
client must start it with keep_alive off, or the process stays after the
client closes (found by a check of the client).
"""

from fastmcp import FastMCP

from src.tools.toolbox import Toolbox
from src.tools.workspace import Workspace

INSTRUCTIONS = (
    "Tools to rank job candidates against a posting. Candidates are known "
    "by pseudonym only. Every judgement of a candidate comes with a quote "
    "copied from the CV; a claim without a quote is not a result."
)


def build_server(
    workspace: Workspace, toolbox: Toolbox | None = None
) -> FastMCP:
    """Make a server whose tools read one workspace.

    Args:
        workspace: The postings and identity-free CVs to work on.
        toolbox: The tools; made from the workspace when not given
            (tests give one with fake model functions).
    """
    toolbox = toolbox or Toolbox(workspace)
    server = FastMCP("citehire", instructions=INSTRUCTIONS)
    for tool in (
        toolbox.list_candidates,
        toolbox.get_requirements,
        toolbox.get_cv,
        toolbox.judge_candidate,
        toolbox.rank_candidates,
    ):
        server.tool(tool)
    return server
