"""A tiny FastMCP server used by the LangGraph and MCP experiment.

It exists only so the experiment has a real stdio server process to start,
stop and crash. It holds no project logic and reads no data.
"""

import os

from fastmcp import FastMCP

mcp = FastMCP("citehire-check")


@mcp.tool
def echo(text: str) -> str:
    """Return the given text unchanged."""
    return text


@mcp.tool
def server_pid() -> int:
    """Return the process id of this server, to watch its life cycle."""
    return os.getpid()


@mcp.tool
def crash() -> str:
    """Kill this server process at once, to see what the client reports."""
    os._exit(1)


if __name__ == "__main__":
    mcp.run()
