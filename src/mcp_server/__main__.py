"""Start the MCP server over stdio for one workspace file.

Run `uv run python -m src.mcp_server --workspace path/to/workspace.json`.
"""

import argparse
import sys
from pathlib import Path

from src.mcp_server.server import build_server
from src.tools.workspace import Workspace, WorkspaceError


def main(argv: list[str] | None = None) -> int:
    """Read the workspace and serve it; return an exit code."""
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--workspace", type=Path, required=True)
    args = parser.parse_args(argv)
    try:
        workspace = Workspace.read(args.workspace)
    except WorkspaceError as error:
        print(f"citehire MCP server: {error}", file=sys.stderr)
        return 2
    # A client starts this process for each run and shows its stderr: the
    # start-up banner and the log line would repeat on every run.
    build_server(workspace).run(show_banner=False, log_level="warning")
    return 0


if __name__ == "__main__":
    sys.exit(main())
