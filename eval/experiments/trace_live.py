"""Check that a real agent run is readable in Phoenix and holds no identity.

The agent runs with a scripted model (no GPU) and the real MCP tools while
tracing writes to Phoenix through the real exporter and the identity scan.
A bug is simulated next to the run: one span carries a fake e-mail address
and one a fake name (Faker canaries, never printed, only counted). Then
Phoenix is asked for the stored spans and the stored text is searched for
the canaries.

Passes when the run's spans are stored as one connected trace, the canaries
are absent, and the two leaking spans were dropped by the scan.

Run with Phoenix up (`task up`): `uv run python -m
eval.experiments.trace_live`. The project is deleted afterwards unless the
run is started with --keep.
"""

import asyncio
import json
import sys

from fastmcp import Client
from opentelemetry.exporter.otlp.proto.grpc.trace_exporter import (
    OTLPSpanExporter,
)

import config
from eval.experiments.phoenix_check import (
    delete_project,
    make_canaries,
    wait_for_spans,
)
from src import tracing
from src.agents import react
from src.knowledge import ollama
from tests.test_mcp_server import make_server

PROJECT = "citehire-trace-live"
# agent.run, two agent.think, one agent.tool, and the clean "bug_free" span.
EXPECTED_SPANS = 5


class Scripted:
    """A model stand-in: asks for the ranking, then answers."""

    def __init__(self) -> None:
        """Start before the first turn."""
        self.turn = 0

    def __call__(
        self, messages: list[dict], tools: list[dict]
    ) -> ollama.ToolChatResult:
        """Return the ranking call on the first turn, the answer after."""
        self.turn += 1
        if self.turn == 1:
            call = ollama.ToolCall("rank_candidates", {"posting_id": "P-1"})
            return ollama.ToolChatResult("", (call,), 700, 20, 0.1)
        return ollama.ToolChatResult("done", (), 900, 30, 0.1)


async def run_agent() -> None:
    """Run the scripted agent over the real tools."""
    async with Client(make_server()) as client:
        tools = await react.ollama_tools(client)
        agent = react.ReactAgent(client, tools, Scripted(), 6)
        await agent.run("Posting id: P-1. Rank all candidates.")


def main() -> int:
    """Run the check, print the counts and return the exit code."""
    keep = "--keep" in sys.argv[1:]
    canaries = make_canaries()
    delete_project(PROJECT)
    exporter = OTLPSpanExporter(endpoint=config.TRACE_ENDPOINT, insecure=True)
    provider = tracing.build_provider(
        exporter, PROJECT, known_values=(canaries.name,)
    )
    tracing.install(provider)
    asyncio.run(run_agent())
    tracer = tracing.tracer()
    with tracer.start_as_current_span("bug_free") as span:
        span.set_attribute("candidate.code", "C-1042")
    with tracer.start_as_current_span("email_bug") as span:
        span.set_attribute("mail.to", canaries.email)
    with tracer.start_as_current_span("name_bug") as span:
        span.set_attribute("note", canaries.name)
    provider.shutdown()
    spans = wait_for_spans(PROJECT, EXPECTED_SPANS)
    text = json.dumps(spans)
    hits = sum(text.count(value) for value in canaries.values())
    ids = {span["context"]["span_id"] for span in spans}
    names = sorted(span["name"] for span in spans)
    roots = [s for s in spans if s["parent_id"] not in ids]
    agent_spans = [s for s in spans if s["name"].startswith("agent.")]
    connected = all(
        s["parent_id"] in ids for s in agent_spans if s["name"] != "agent.run"
    )
    print(f"stored={len(spans)} roots={len(roots)} spans={names}")
    print(f"canary_hits={hits}")
    if not keep:
        delete_project(PROJECT)
    ok = (
        len(spans) == EXPECTED_SPANS
        and connected
        and hits == 0
        and "email_bug" not in names
        and "name_bug" not in names
    )
    print(f"run readable in Phoenix, no identity in it: {ok}")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
