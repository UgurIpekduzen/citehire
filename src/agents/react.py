"""A plain ReAct agent as a LangGraph graph.

The loop is the usual one: the model reads the conversation and either
asks for tools or gives its final answer; the tools run through an MCP
client and their answers go back into the conversation; and so on.

"Plain" is the point of this level (CITE-190): no pre-step, no critic, no
hint about which tool to use first. It is the first row of the ablation,
to be beaten by the pre-step (CITE-191) and the critic (CITE-192).

Rules that keep the agent bounded (planning document, "sinirli ozerklik"):

- at most MAX_STEPS model calls per run; the run then stops with a
  failure and keeps what it has;
- the model sees only what the tools answer, and the tools show no
  identity (src/tools); the agent code does not import src/identity;
- the context window is 8192 tokens, shared by the tool descriptions, the
  conversation and the answer. A prompt that does not fit stops the run
  with the failure "context"; it is not cut silently (src/knowledge/
  ollama.py);
- a tool that fails is reported to the model as text, so it can correct
  itself; the failure is recorded in the run either way.

The graph holds no state between runs. The calls of a run are recorded
(`CallRecord`) so that their accuracy can be measured.
"""

import asyncio
import json
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import TypedDict

from fastmcp import Client
from langgraph.graph import END, StateGraph

from src import tracing
from src.knowledge import ollama

MAX_STEPS = 10
# What the model is told. Kept short: the tool descriptions already use
# about 600 tokens of the 8192. The format of the answer comes with the task,
# so the same agent ranks a pool or answers a question.
SYSTEM_PROMPT = (
    "You answer questions about job candidates and rank them for a "
    "posting by using tools. Candidates are known by pseudonym only. Use "
    "what the tools tell you and do not guess. When you are done, answer "
    "with only the JSON the task asks for and nothing else."
)

Chat = Callable[[list[dict], list[dict]], ollama.ToolChatResult]


@dataclass(frozen=True)
class CallRecord:
    """One tool call of a run and whether it worked."""

    name: str
    arguments: dict
    ok: bool
    error: str = ""


@dataclass(frozen=True)
class AgentRun:
    """What one run of the agent did."""

    answer: str | None
    calls: tuple[CallRecord, ...]
    steps: int
    failure: str | None
    max_prompt_tokens: int
    model_seconds: float
    # Set by a pre-step; None for the plain agent or when routing failed.
    intent: str | None = None
    route_seconds: float = 0.0
    # What the critic decided about the final reply, or None.
    verdict: str | None = None


class AgentState(TypedDict):
    """The state that moves through the graph."""

    messages: list[dict]
    pending: list[ollama.ToolCall]
    calls: list[CallRecord]
    steps: int
    answer: str | None
    failure: str | None
    max_prompt_tokens: int
    model_seconds: float
    # The tools offered to the model; None offers all of them.
    allowed: list[str] | None
    intent: str | None
    route_seconds: float
    verdict: str | None


@dataclass
class ReactAgent:
    """A ReAct loop over the tools of one MCP client."""

    client: Client
    tools: list[dict]
    chat: Chat = ollama.chat_with_tools
    max_steps: int = MAX_STEPS
    system_prompt: str = SYSTEM_PROMPT
    graph: object = field(init=False, repr=False)

    def __post_init__(self) -> None:
        """Build the graph once."""
        self.graph = self.build_graph()

    def build_graph(self) -> object:
        """Build and compile the think-and-act loop."""
        flow = StateGraph(AgentState)
        flow.add_node("think", self.think)
        flow.add_node("act", self.act)
        flow.set_entry_point("think")
        flow.add_conditional_edges(
            "think", self.route, {"act": "act", "end": END}
        )
        flow.add_edge("act", "think")
        return flow.compile()

    def offered(self, state: AgentState) -> list[dict]:
        """Return the tools the model may use in this run."""
        allowed = state["allowed"]
        if allowed is None:
            return self.tools
        return [t for t in self.tools if t["function"]["name"] in allowed]

    async def think(self, state: AgentState) -> dict:
        """Ask the model what to do next."""
        if state["steps"] >= self.max_steps:
            return {"failure": "step limit"}
        with tracing.tracer().start_as_current_span("agent.think") as span:
            span.set_attribute("agent.step", state["steps"] + 1)
            try:
                result = await asyncio.to_thread(
                    self.chat, state["messages"], self.offered(state)
                )
            except (ollama.PromptTooLongError, ollama.TruncatedPromptError):
                span.set_attribute("agent.failure", "context")
                return {"failure": "context"}
            except ollama.OllamaError:
                span.set_attribute("agent.failure", "model")
                return {"failure": "model"}
            span.set_attribute("agent.tool_calls", len(result.tool_calls))
            span.set_attribute("agent.prompt_tokens", result.prompt_tokens)
            span.set_attribute("agent.output_tokens", result.output_tokens)
        message: dict = {"role": "assistant", "content": result.content}
        if result.tool_calls:
            message["tool_calls"] = [
                {"function": {"name": c.name, "arguments": c.arguments}}
                for c in result.tool_calls
            ]
        return {
            "messages": [*state["messages"], message],
            "pending": list(result.tool_calls),
            "answer": None if result.tool_calls else result.content,
            "steps": state["steps"] + 1,
            "max_prompt_tokens": max(
                state["max_prompt_tokens"], result.prompt_tokens
            ),
            "model_seconds": state["model_seconds"] + result.seconds,
        }

    async def act(self, state: AgentState) -> dict:
        """Run the tools the model asked for and add their answers."""
        messages = list(state["messages"])
        calls = list(state["calls"])
        allowed = state["allowed"]
        for call in state["pending"]:
            if allowed is not None and call.name not in allowed:
                # The model named a tool it was not offered.
                ok, text = False, "error: this tool is not allowed here"
            else:
                ok, text = await self.traced_tool(call)
            calls.append(
                CallRecord(
                    call.name,
                    call.arguments,
                    ok,
                    "" if ok else text[:200],
                )
            )
            messages.append(
                {"role": "tool", "tool_name": call.name, "content": text}
            )
        return {"messages": messages, "calls": calls, "pending": []}

    async def traced_tool(self, call: ollama.ToolCall) -> tuple[bool, str]:
        """Run one tool inside a span.

        The span holds the tool's name, the names of its arguments (not
        their values), whether it worked and how long the answer was.
        """
        with tracing.tracer().start_as_current_span("agent.tool") as span:
            span.set_attribute("tool.name", call.name)
            span.set_attribute(
                "tool.arguments", ",".join(sorted(call.arguments))
            )
            ok, text = await self.run_tool(call)
            span.set_attribute("tool.ok", ok)
            span.set_attribute("tool.answer_length", len(text))
            return ok, text

    async def run_tool(self, call: ollama.ToolCall) -> tuple[bool, str]:
        """Call one tool through the client; return success and its text."""
        try:
            answer = await self.client.call_tool(
                call.name, call.arguments, raise_on_error=False
            )
        except Exception as error:  # a broken server must not end the run
            return False, f"error: {type(error).__name__}: {error}"
        if answer.structured_content is not None:
            text = json.dumps(answer.structured_content, ensure_ascii=False)
        else:
            text = "".join(
                getattr(part, "text", "") for part in answer.content
            )
        return (not answer.is_error), text

    def route(self, state: AgentState) -> str:
        """Go on to the tools when the model asked for any."""
        if state["failure"] or state["answer"] is not None:
            return "end"
        return "act" if state["pending"] else "end"

    def start_state(self, task: str) -> AgentState:
        """Make the state a run starts from."""
        return {
            "messages": [
                {"role": "system", "content": self.system_prompt},
                {"role": "user", "content": task},
            ],
            "pending": [],
            "calls": [],
            "steps": 0,
            "answer": None,
            "failure": None,
            "max_prompt_tokens": 0,
            "model_seconds": 0.0,
            "allowed": None,
            "intent": None,
            "route_seconds": 0.0,
            "verdict": None,
        }

    async def run(self, task: str) -> AgentRun:
        """Run the agent on a task and return what it did."""
        with tracing.tracer().start_as_current_span("agent.run") as span:
            final = await self.graph.ainvoke(
                self.start_state(task),
                {"recursion_limit": 2 * self.max_steps + 8},
            )
            span.set_attribute("agent.steps", final["steps"])
            span.set_attribute("agent.failure", final["failure"] or "")
        return AgentRun(
            final["answer"],
            tuple(final["calls"]),
            final["steps"],
            final["failure"],
            final["max_prompt_tokens"],
            final["model_seconds"],
            final["intent"],
            final["route_seconds"],
        )


async def ollama_tools(client: Client) -> list[dict]:
    """Describe the tools of an MCP client in the model server's format."""
    return [
        {
            "type": "function",
            "function": {
                "name": tool.name,
                "description": tool.description or "",
                "parameters": tool.input_schema,
            },
        }
        for tool in await client.list_tools()
    ]
