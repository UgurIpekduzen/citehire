"""Experiment: how LangGraph and the MCP client behave at their edges.

Four behaviours are checked without a real language model (a
scripted stand-in drives the graphs, so the result does not depend on
qwen3:8b):

1. version fit at run time: a FastMCP server starts as a separate stdio
   process, the client lists its tools and calls one;
2. process life cycle: the server ends when the client closes (only with
   keep_alive off), and the client reports a crashed server instead of
   hanging;
3. `interrupt`: a graph stops at the approval point, continues on approval
   and does not continue on refusal;
4. step limits: at most 8 steps, the same tool with the same arguments at
   most 2 times, at most 2 corrections; past a limit the answer is "cannot
   answer".

Two client paths are tried for 1 and 2: `langchain-mcp-adapters` and the
`fastmcp` client. The script prints one line per check and repeat and the
installed versions; it exits 1 when a check fails. It needs no service.
"""

import argparse
import asyncio
import os
import signal
import sys
import time
from dataclasses import dataclass
from functools import partial
from importlib import metadata
from pathlib import Path
from typing import TypedDict

from fastmcp import Client
from fastmcp.client import StdioTransport
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.errors import GraphRecursionError
from langgraph.graph import END, START, StateGraph
from langgraph.types import Command, interrupt

from src import system

SERVER = Path(__file__).with_name("mcp_check_server.py")
PACKAGES = ("fastmcp", "mcp", "langchain-mcp-adapters", "langgraph")

# A crashed server must be reported within this time; longer means a hang.
CRASH_TIMEOUT_SECONDS = 20
# The server process should be gone this soon after the client closes.
EXIT_WAIT_SECONDS = 5

# Limits from the project's autonomy rule (Ek A, "Ozerklik siniri").
MAX_STEPS = 8
MAX_SAME_CALL = 2
MAX_CORRECTIONS = 2
GAVE_UP = "cannot answer"

# Tool calls timed for the latency line, over one open session.
CALLS_TIMED = 30


@dataclass(frozen=True)
class Outcome:
    """The result of one check run."""

    name: str
    ok: bool
    detail: str


def versions() -> dict[str, str]:
    """Read the installed version of every package under test.

    A package that is not installed (the adapter is not a project
    dependency) shows as "not installed".
    """
    found = {}
    for name in PACKAGES:
        try:
            found[name] = metadata.version(name)
        except metadata.PackageNotFoundError:
            found[name] = "not installed"
    return found


def fastmcp_client(keep_alive: bool = False) -> Client:
    """Make a fastmcp client that starts the check server over stdio.

    Args:
        keep_alive: The transport's own default is True, which leaves the
            server running after the client closes (found by this check);
            the project sets False.
    """
    transport = StdioTransport(
        command=sys.executable,
        args=[str(SERVER)],
        keep_alive=keep_alive,
    )
    return Client(transport)


def adapter_client() -> object:
    """Make a langchain-mcp-adapters client for the check server."""
    from langchain_mcp_adapters.client import MultiServerMCPClient

    return MultiServerMCPClient(
        {
            "check": {
                "transport": "stdio",
                "command": sys.executable,
                "args": [str(SERVER)],
            }
        }
    )


def alive(pid: int) -> bool:
    """Tell whether a process with this id is still running."""
    if system.WINDOWS:
        return system.alive(pid)
    try:
        state = Path(f"/proc/{pid}/stat").read_text().rsplit(")", 1)[1]
    except FileNotFoundError:
        return False
    # A finished child that nobody has collected yet (state Z) is not
    # running; `os.kill(pid, 0)` would still call it alive.
    return state.split()[0] != "Z"


async def wait_gone(pid: int) -> bool:
    """Wait a few seconds for a process to end; tell whether it did."""
    deadline = time.monotonic() + EXIT_WAIT_SECONDS
    while time.monotonic() < deadline:
        if not alive(pid):
            return True
        await asyncio.sleep(0.1)
    return not alive(pid)


async def check_fastmcp_call() -> Outcome:
    """List the tools and call one through the fastmcp client."""
    async with fastmcp_client() as client:
        names = sorted(t.name for t in await client.list_tools())
        reply = await client.call_tool("echo", {"text": "ping"})
    ok = names == ["crash", "echo", "server_pid"] and reply.data == "ping"
    return Outcome("fastmcp client: list and call", ok, f"tools {names}")


async def check_adapter_call() -> Outcome:
    """List the tools and call one through langchain-mcp-adapters."""
    try:
        client = adapter_client()
    except ImportError as error:
        return Outcome("adapters: import", False, f"{error}")
    tools = await client.get_tools()
    by_name = {tool.name: tool for tool in tools}
    reply = await by_name["echo"].ainvoke({"text": "ping"})
    ok = "ping" in str(reply)
    return Outcome("adapters: list and call", ok, f"tools {sorted(by_name)}")


async def check_adapter_sessions() -> Outcome:
    """Find out whether the adapter starts one server per tool call."""
    try:
        client = adapter_client()
    except ImportError as error:
        return Outcome("adapters: process per call", False, f"{error}")
    by_name = {t.name: t for t in await client.get_tools()}
    first = await by_name["server_pid"].ainvoke({})
    second = await by_name["server_pid"].ainvoke({})
    same = str(first) == str(second)
    return Outcome(
        "adapters: process per call",
        True,
        "one shared server" if same else "a new server for every call",
    )


async def check_exit_with_client(keep_alive: bool) -> Outcome:
    """Check whether the server process ends when the client closes.

    With keep_alive False it must end; with the library default (True) the
    check expects it to stay, which documents why the project sets False.
    """
    async with fastmcp_client(keep_alive) as client:
        pid = (await client.call_tool("server_pid", {})).data
        running = alive(pid)
    gone = await wait_gone(pid)
    if not gone:
        os.kill(pid, signal.SIGTERM)
    return Outcome(
        f"server after client closes (keep_alive={keep_alive})",
        running and gone == (not keep_alive),
        f"pid {pid}, running inside: {running}, gone after: {gone}",
    )


async def check_latency() -> Outcome:
    """Measure the server start time and the cost of one tool call."""
    started = time.perf_counter()
    async with fastmcp_client() as client:
        await client.list_tools()
        ready = time.perf_counter() - started
        times = []
        for _ in range(CALLS_TIMED):
            begin = time.perf_counter()
            await client.call_tool("echo", {"text": "ping"})
            times.append((time.perf_counter() - begin) * 1000)
    mean = sum(times) / len(times)
    spread = (sum((t - mean) ** 2 for t in times) / len(times)) ** 0.5
    return Outcome(
        "latency (fastmcp, stdio)",
        True,
        f"start {ready * 1000:.0f} ms; call n={CALLS_TIMED}, "
        f"mean {mean:.1f} ms, sd {spread:.1f} ms",
    )


async def check_server_crash() -> Outcome:
    """Check what the client reports when the server dies mid-call."""
    started = time.monotonic()
    try:
        async with fastmcp_client() as client:
            await asyncio.wait_for(
                client.call_tool("crash", {}), CRASH_TIMEOUT_SECONDS
            )
    except TimeoutError:
        return Outcome("server crash", False, "client hung until timeout")
    except Exception as error:  # noqa: BLE001 - the type is the finding
        seconds = time.monotonic() - started
        return Outcome(
            "server crash",
            True,
            f"{type(error).__name__} after {seconds:.1f} s",
        )
    return Outcome("server crash", False, "no error was reported")


class ApprovalState(TypedDict):
    """State of the approval graph."""

    proposal: str
    approved: bool
    sent: list[str]


def propose(state: ApprovalState) -> dict:
    """Put a proposal in the state, as the agent would."""
    return {"proposal": "invite candidate C-1042", "sent": []}


def ask_human(state: ApprovalState) -> dict:
    """Stop the graph until a person answers; keep the answer."""
    answer = interrupt({"question": state["proposal"]})
    return {"approved": answer == "approve"}


def send(state: ApprovalState) -> dict:
    """Stand in for the irreversible action."""
    return {"sent": state["sent"] + [state["proposal"]]}


def after_human(state: ApprovalState) -> str:
    """Go on to the action only with an approval."""
    return "send" if state["approved"] else END


def approval_graph() -> object:
    """Build the approval graph with an in-memory checkpoint."""
    graph = StateGraph(ApprovalState)
    graph.add_node("propose", propose)
    graph.add_node("ask_human", ask_human)
    graph.add_node("send", send)
    graph.add_edge(START, "propose")
    graph.add_edge("propose", "ask_human")
    graph.add_conditional_edges("ask_human", after_human)
    graph.add_edge("send", END)
    return graph.compile(checkpointer=InMemorySaver())


def check_interrupt(answer: str) -> Outcome:
    """Run the approval graph and answer it; check what was sent."""
    graph = approval_graph()
    config = {"configurable": {"thread_id": f"t-{answer}"}}
    paused = graph.invoke({"sent": []}, config)
    stopped = "__interrupt__" in paused and not paused.get("sent")
    final = graph.invoke(Command(resume=answer), config)
    expected = ["invite candidate C-1042"] if answer == "approve" else []
    ok = stopped and final["sent"] == expected
    return Outcome(
        f"interrupt: {answer}",
        ok,
        f"stopped at approval: {stopped}, sent: {final['sent']}",
    )


class LoopState(TypedDict):
    """State of the step-limit graph."""

    index: int
    calls: list[tuple[str, str]]
    corrections: int
    answer: str


def agent_step(script: list[dict], state: LoopState) -> dict:
    """Take the next scripted action unless a limit has been reached."""
    calls = state["calls"]
    if state["index"] >= len(script):
        return {"answer": "done"}
    action = script[state["index"]]
    call = (action["tool"], action["args"])
    corrections = state["corrections"] + int(action.get("fix", False))
    if (
        len(calls) >= MAX_STEPS
        or calls.count(call) >= MAX_SAME_CALL
        or corrections > MAX_CORRECTIONS
    ):
        return {"answer": GAVE_UP}
    return {
        "index": state["index"] + 1,
        "calls": calls + [call],
        "corrections": corrections,
    }


def keep_going(state: LoopState) -> str:
    """Stop once the agent has produced an answer."""
    return END if state["answer"] else "agent"


def loop_graph(script: list[dict]) -> object:
    """Build the step-limit graph around a scripted stand-in model."""
    graph = StateGraph(LoopState)
    graph.add_node("agent", partial(agent_step, script))
    graph.add_edge(START, "agent")
    graph.add_conditional_edges("agent", keep_going)
    return graph.compile()


def run_loop(script: list[dict], recursion_limit: int = 50) -> LoopState:
    """Run a scripted agent from an empty state."""
    start = {"index": 0, "calls": [], "corrections": 0, "answer": ""}
    return loop_graph(script).invoke(
        start, {"recursion_limit": recursion_limit}
    )


def check_limits() -> list[Outcome]:
    """Check the three limits and LangGraph's own recursion limit."""
    same = [{"tool": "search", "args": "python"}] * 4
    many = [{"tool": "search", "args": str(n)} for n in range(20)]
    fixes = [{"tool": "fix", "args": str(n), "fix": True} for n in range(5)]
    short = [{"tool": "search", "args": str(n)} for n in range(3)]
    same_run = run_loop(same)
    many_run = run_loop(many)
    fix_run = run_loop(fixes)
    short_run = run_loop(short)
    try:
        run_loop(many, recursion_limit=3)
        backstop = "no error"
    except GraphRecursionError:
        backstop = "GraphRecursionError"
    return [
        Outcome(
            "limit: same call twice",
            same_run["answer"] == GAVE_UP and len(same_run["calls"]) == 2,
            f"{len(same_run['calls'])} calls, answer {same_run['answer']!r}",
        ),
        Outcome(
            "limit: 8 steps",
            many_run["answer"] == GAVE_UP and len(many_run["calls"]) == 8,
            f"{len(many_run['calls'])} calls, answer {many_run['answer']!r}",
        ),
        Outcome(
            "limit: 2 corrections",
            fix_run["answer"] == GAVE_UP and fix_run["corrections"] == 2,
            f"{fix_run['corrections']} corrections",
        ),
        Outcome(
            "limit: short run is not cut",
            short_run["answer"] == "done" and len(short_run["calls"]) == 3,
            f"answer {short_run['answer']!r}",
        ),
        Outcome(
            "langgraph recursion_limit as a backstop",
            backstop == "GraphRecursionError",
            backstop,
        ),
    ]


async def run_once() -> list[Outcome]:
    """Run every check one time."""
    outcomes = [await check_fastmcp_call(), await check_adapter_call()]
    outcomes.append(await check_adapter_sessions())
    outcomes.append(await check_exit_with_client(False))
    outcomes.append(await check_exit_with_client(True))
    outcomes.append(await check_server_crash())
    outcomes.append(await check_latency())
    outcomes.extend([check_interrupt("approve"), check_interrupt("reject")])
    outcomes.extend(check_limits())
    return outcomes


async def run_guarded() -> list[Outcome]:
    """Run once; turn an unexpected error into one failed outcome."""
    try:
        return await run_once()
    except Exception as error:  # noqa: BLE001 - reported, not hidden
        return [Outcome("run", False, f"{type(error).__name__}: {error}")]


def main() -> int:
    """Run the experiment, print the table and return the exit code."""
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--repeat", type=int, default=5)
    args = parser.parse_args()
    print("versions:", ", ".join(f"{k} {v}" for k, v in versions().items()))
    failed = 0
    tally: dict[str, list[bool]] = {}
    details: dict[str, str] = {}
    for _ in range(args.repeat):
        for outcome in asyncio.run(run_guarded()):
            tally.setdefault(outcome.name, []).append(outcome.ok)
            details[outcome.name] = outcome.detail
    for name, results in tally.items():
        passed = sum(results)
        mark = "ok  " if passed == len(results) else "FAIL"
        failed += passed != len(results)
        print(f"{mark} {name}: {passed}/{len(results)} | {details[name]}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
