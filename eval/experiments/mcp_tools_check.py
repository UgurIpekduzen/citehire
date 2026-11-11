"""Call the real MCP server with the real model on one golden pool.

Written in CITE-189. It writes one dev ranking example of the golden set
into a workspace file, starts `python -m src.mcp_server` as a process
over stdio, calls each tool through a client and prints the time of every
call. The ranking that comes back through the server is scored against the
labels (nDCG@5), as a check that the tools give the same order a direct
call would. Needs `task up` and the GPU.

Run `uv run python -m eval.experiments.mcp_tools_check`.
"""

import asyncio
import os
import sys
import tempfile
import time
from pathlib import Path

from fastmcp import Client
from fastmcp.client import StdioTransport

from eval import golden, metrics
from src.tools.workspace import Workspace

ROOT = Path(__file__).parent.parent.parent
EXAMPLE_ID = "ranking-010"


def pool_workspace(example: golden.RankingExample) -> tuple[Workspace, dict]:
    """Make a workspace of one pool and a map of pseudonym to grade."""
    cvs: dict[str, str] = {}
    grades: dict[str, int] = {}
    for candidate in example.candidates:
        pseudonym = candidate.cv_text.split(".", 1)[0].removeprefix(
            "Candidate "
        )
        cvs[pseudonym] = candidate.cv_text.split(". ", 1)[1]
        grades[pseudonym] = candidate.relevance
    return Workspace({"P-1": example.posting_text}, cvs), grades


async def timed(client: Client, name: str, arguments: dict) -> tuple:
    """Call a tool; return its structured answer and the seconds taken."""
    started = time.perf_counter()
    answer = await client.call_tool(name, arguments)
    return answer.structured_content, time.perf_counter() - started


async def run(path: Path, grades: dict[str, int]) -> None:
    """Start the server and call every tool once, printing the times."""
    transport = StdioTransport(
        command=sys.executable,
        args=["-m", "src.mcp_server", "--workspace", str(path)],
        cwd=str(ROOT),
        env={**os.environ, "PYTHONPATH": str(ROOT)},
        keep_alive=False,
    )
    async with Client(transport) as client:
        names, seconds = await timed(client, "list_candidates", {})
        print(f"list_candidates: {len(names['result'])} in {seconds:.3f} s")
        found, seconds = await timed(
            client, "get_requirements", {"posting_id": "P-1"}
        )
        skills = [r["skill"] for r in found["requirements"]]
        print(f"get_requirements: {skills} in {seconds:.1f} s")
        first = names["result"][0]
        judged, seconds = await timed(
            client,
            "judge_candidate",
            {"posting_id": "P-1", "pseudonym": first},
        )
        print(f"judge_candidate {first}: {seconds:.1f} s")
        for item in judged["judgements"]:
            print(f"  {item['skill']}: {item['status']} | {item['quote']}")
        ranked, seconds = await timed(
            client, "rank_candidates", {"posting_id": "P-1"}
        )
        print(f"rank_candidates: {len(ranked['ranking'])} in {seconds:.1f} s")
        order = [row["pseudonym"] for row in ranked["ranking"]]
        again, seconds = await timed(
            client, "rank_candidates", {"posting_id": "P-1"}
        )
        print(f"rank_candidates again (from memory): {seconds:.3f} s")
        assert again == ranked
        gains = [grades[p] for p in order]
        print(f"grades in the order the server gave: {gains}")
        print(f"nDCG@5 of that order: {metrics.ndcg_at_k(gains, 5):.3f}")


def main() -> None:
    """Run the check on the example named in EXAMPLE_ID."""
    example = next(
        e for e in golden.load() if e.kind == "ranking" and e.id == EXAMPLE_ID
    )
    workspace, grades = pool_workspace(example)
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "workspace.json"
        workspace.write(path)
        asyncio.run(run(path, grades))


if __name__ == "__main__":
    main()
