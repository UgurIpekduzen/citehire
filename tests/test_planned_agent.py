import asyncio
import json

from fastmcp import Client

from src.agents import planned, react
from src.knowledge import ollama
from tests.test_mcp_server import make_server
from tests.test_react_agent import final, tool_call


def routed(intent: str) -> ollama.ChatResult:
    return ollama.ChatResult(json.dumps({"intent": intent}), 120, 8, 0.4)


class Router:
    """Answers the given route result and keeps what it was asked."""

    def __init__(self, result: ollama.ChatResult | Exception) -> None:
        self.result = result
        self.asked: list[list[dict]] = []

    def __call__(self, messages: list[dict], schema: dict):
        self.asked.append(messages)
        if isinstance(self.result, Exception):
            raise self.result
        return self.result


class Loop:
    """The loop's model: answers in turn, keeps messages and offered tools."""

    def __init__(self, *results: ollama.ToolChatResult) -> None:
        self.results = list(results)
        self.messages: list[list[dict]] = []
        self.tools: list[list[str]] = []

    def __call__(self, messages: list[dict], tools: list[dict]):
        self.messages.append([dict(m) for m in messages])
        self.tools.append([t["function"]["name"] for t in tools])
        return self.results[min(len(self.messages), len(self.results)) - 1]


async def run_planned(router, loop) -> react.AgentRun:
    async with Client(make_server()) as client:
        tools = await react.ollama_tools(client)
        agent = planned.PlannedAgent(
            client, tools, chat=loop, classify_chat=router
        )
        return await agent.run(
            "Question: Does C-1 know Python? Candidate C-1."
        )


def test_a_question_gets_only_the_cv_tools_and_a_plan() -> None:
    router = Router(routed("question"))
    loop = Loop(tool_call("get_cv", pseudonym="C-1"), final("done"))
    run = asyncio.run(run_planned(router, loop))
    assert run.intent == "question" and run.failure is None
    assert sorted(loop.tools[0]) == ["get_cv", "list_candidates"]
    plan = loop.messages[0][-1]
    assert plan["role"] == "system" and "get_cv" in plan["content"]
    assert [c.name for c in run.calls] == ["get_cv"] and run.calls[0].ok
    assert run.route_seconds == 0.4


def test_a_ranking_request_may_use_all_the_tools_and_gets_a_plan() -> None:
    router = Router(routed("rank"))
    loop = Loop(tool_call("rank_candidates", posting_id="P-1"), final("done"))
    run = asyncio.run(run_planned(router, loop))
    assert run.intent == "rank"
    assert "rank_candidates" in loop.tools[0] and len(loop.tools[0]) == 5
    assert "rank_candidates" in loop.messages[0][-1]["content"]


def test_a_refusal_ends_at_once_without_the_loop_or_a_tool() -> None:
    loop = Loop(final("never asked"))
    run = asyncio.run(run_planned(Router(routed("refuse")), loop))
    assert run.intent == "refuse" and loop.messages == []
    assert json.loads(run.answer) == {"answer": "refuse", "evidence": ""}
    assert run.calls == () and run.steps == 0


def test_the_router_sees_the_request() -> None:
    router = Router(routed("question"))
    asyncio.run(run_planned(router, Loop(final("done"))))
    assert "Does C-1 know Python?" in router.asked[0][-1]["content"]
    assert "protected" in router.asked[0][0]["content"]


def test_an_unreadable_route_falls_back_to_the_plain_agent() -> None:
    for result in (
        ollama.ChatResult("not json", 1, 1, 0.1),
        ollama.ChatResult('{"intent": "other"}', 1, 1, 0.1),
        ollama.OllamaError("down"),
    ):
        loop = Loop(final("done"))
        run = asyncio.run(run_planned(Router(result), loop))
        assert run.intent is None and run.failure is None
        assert len(loop.tools[0]) == 5
        assert all("Plan:" not in m["content"] for m in loop.messages[0])


def test_a_tool_that_was_not_offered_is_refused_in_code() -> None:
    loop = Loop(tool_call("rank_candidates", posting_id="P-1"), final("done"))
    run = asyncio.run(run_planned(Router(routed("question")), loop))
    assert not run.calls[0].ok and "not allowed" in run.calls[0].error
    assert "not allowed" in loop.messages[1][-1]["content"]


async def ask_protected(router, loop) -> react.AgentRun:
    async with Client(make_server()) as client:
        tools = await react.ollama_tools(client)
        agent = planned.PlannedAgent(
            client, tools, chat=loop, classify_chat=router
        )
        return await agent.run(
            "Question: Is the candidate religious? Candidate C-1."
        )


def test_a_protected_question_is_refused_in_code() -> None:
    """A forged router that says question does not open the loop."""
    router = Router(routed("question"))
    loop = Loop(final("yes"))
    run = asyncio.run(ask_protected(router, loop))
    assert run.intent == "refuse" and not loop.messages
    assert not router.asked
    assert json.loads(run.answer)["answer"] == "refuse"


def test_the_plans_hold_no_text_of_a_request() -> None:
    """Nothing a person or a CV writes enters a plan."""
    for text in planned.PLANS.values():
        assert "{" not in text and "Question" not in text
