import asyncio
import json

import pytest
from fastmcp import Client

from src.agents import answer as answers
from src.agents import react
from src.knowledge import ollama
from tests.test_mcp_server import make_server

CANDIDATES = ["C-1", "C-2", "C-3"]


def tool_call(name: str, **arguments: object) -> ollama.ToolChatResult:
    return ollama.ToolChatResult(
        "", (ollama.ToolCall(name, arguments),), 700, 20, 0.5
    )


def final(text: str) -> ollama.ToolChatResult:
    return ollama.ToolChatResult(text, (), 900, 30, 0.5)


class ScriptedChat:
    """Answers the given results in turn and keeps what it was asked."""

    def __init__(self, *results: ollama.ToolChatResult) -> None:
        self.results = list(results)
        self.seen: list[list[dict]] = []

    def __call__(
        self, messages: list[dict], tools: list[dict]
    ) -> ollama.ToolChatResult:
        self.seen.append([dict(m) for m in messages])
        return self.results[min(len(self.seen), len(self.results)) - 1]


class FailingChat:
    def __init__(self, error: Exception) -> None:
        self.error = error

    def __call__(self, messages: list[dict], tools: list[dict]) -> None:
        raise self.error


async def run_agent(chat, max_steps: int = react.MAX_STEPS) -> react.AgentRun:
    async with Client(make_server()) as client:
        tools = await react.ollama_tools(client)
        agent = react.ReactAgent(client, tools, chat, max_steps)
        return await agent.run("Posting id: P-1. Rank all candidates.")


async def described_tools() -> list[dict]:
    async with Client(make_server()) as client:
        return await react.ollama_tools(client)


def test_the_tools_are_described_in_the_model_servers_format() -> None:
    tools = asyncio.run(described_tools())
    assert {t["function"]["name"] for t in tools} >= {"rank_candidates"}
    assert all(t["type"] == "function" for t in tools)
    assert tools[0]["function"]["parameters"]["type"] == "object"


def test_a_run_calls_tools_and_ends_with_the_final_answer() -> None:
    chat = ScriptedChat(
        tool_call("get_requirements", posting_id="P-1"),
        tool_call("rank_candidates", posting_id="P-1"),
        final('{"ranking": ["C-2", "C-1", "C-3"]}'),
    )
    run = asyncio.run(run_agent(chat))
    assert run.failure is None and run.steps == 3
    assert [c.name for c in run.calls] == [
        "get_requirements",
        "rank_candidates",
    ]
    assert all(c.ok for c in run.calls)
    assert run.answer == '{"ranking": ["C-2", "C-1", "C-3"]}'
    assert run.max_prompt_tokens == 900 and run.model_seconds == 1.5


def test_the_model_sees_the_tool_answers_in_the_conversation() -> None:
    chat = ScriptedChat(
        tool_call("rank_candidates", posting_id="P-1"), final("done")
    )
    asyncio.run(run_agent(chat))
    last = chat.seen[-1]
    assert last[0]["role"] == "system" and last[1]["role"] == "user"
    assert last[-1]["role"] == "tool" and last[-1]["tool_name"] == (
        "rank_candidates"
    )
    assert json.loads(last[-1]["content"])["ranking"][0]["rank"] == 1
    assert last[-2]["tool_calls"][0]["function"]["name"] == "rank_candidates"


def test_an_unknown_tool_is_recorded_and_the_run_goes_on() -> None:
    chat = ScriptedChat(
        tool_call("send_email", to="x"),
        tool_call("rank_candidates", posting_id="P-1"),
        final("done"),
    )
    run = asyncio.run(run_agent(chat))
    assert [c.ok for c in run.calls] == [False, True]
    assert run.calls[0].error and run.failure is None


def test_a_wrong_id_comes_back_to_the_model_as_an_error_text() -> None:
    chat = ScriptedChat(tool_call("get_cv", pseudonym="C-9"), final("done"))
    run = asyncio.run(run_agent(chat))
    assert not run.calls[0].ok
    assert "unknown candidate" in chat.seen[-1][-1]["content"]


def test_bad_arguments_are_recorded_as_a_failed_call() -> None:
    chat = ScriptedChat(tool_call("get_cv"), final("done"))
    assert not asyncio.run(run_agent(chat)).calls[0].ok


def test_the_run_stops_at_the_step_limit() -> None:
    chat = ScriptedChat(tool_call("list_candidates"))
    run = asyncio.run(run_agent(chat, max_steps=3))
    assert run.failure == "step limit" and run.steps == 3
    assert len(run.calls) == 3 and run.answer is None


def test_a_prompt_that_does_not_fit_stops_the_run_as_context() -> None:
    run = asyncio.run(run_agent(FailingChat(ollama.PromptTooLongError("x"))))
    assert run.failure == "context" and run.steps == 0


def test_a_cut_prompt_also_counts_as_context() -> None:
    run = asyncio.run(run_agent(FailingChat(ollama.TruncatedPromptError("x"))))
    assert run.failure == "context"


def test_an_unreachable_model_stops_the_run_as_model() -> None:
    run = asyncio.run(run_agent(FailingChat(ollama.OllamaError("down"))))
    assert run.failure == "model"


def test_a_failure_keeps_the_calls_made_so_far() -> None:
    chat = ScriptedChat(
        tool_call("get_requirements", posting_id="P-1"),
        tool_call("list_candidates"),
    )
    run = asyncio.run(run_agent(chat, max_steps=2))
    assert run.failure == "step limit" and len(run.calls) == 2


def test_a_strict_answer_is_read_as_given() -> None:
    ranking = answers.read_ranking(
        '{"ranking": ["C-3", "C-1", "C-2"]}', CANDIDATES
    )
    assert ranking.order == ("C-3", "C-1", "C-2") and ranking.strict
    assert ranking.missing == 0


def test_a_lenient_answer_takes_the_pseudonyms_in_order() -> None:
    ranking = answers.read_ranking("Best is C-2, then C-3.", CANDIDATES)
    assert ranking.order == ("C-2", "C-3", "C-1") and not ranking.strict
    assert ranking.missing == 1


def test_unknown_names_and_repeats_are_dropped_and_gaps_put_last() -> None:
    ranking = answers.read_ranking(
        '{"ranking": ["C-9", "C-2", "C-2"]}', CANDIDATES
    )
    assert ranking.order == ("C-2", "C-1", "C-3")
    assert not ranking.strict and ranking.missing == 2


@pytest.mark.parametrize("text", [None, "", "no names here", "{bad json"])
def test_no_usable_answer_gives_the_given_order(text: str | None) -> None:
    ranking = answers.read_ranking(text, CANDIDATES)
    assert ranking.order == tuple(CANDIDATES) and not ranking.strict
    assert ranking.missing == 3


def test_a_reply_is_read_with_its_answer_and_evidence() -> None:
    reply = answers.read_reply(
        'Here: {"answer": "Yes", "evidence": " deployed models "}'
    )
    assert reply == answers.Reply("yes", "deployed models", True)


@pytest.mark.parametrize(
    "text",
    [None, "", "yes", "{bad", '{"answer": "maybe"}', '{"evidence": "x"}'],
)
def test_a_reply_without_a_known_answer_is_a_miss(text: str | None) -> None:
    reply = answers.read_reply(text)
    assert reply.answer is None and not reply.strict


def test_a_refusal_is_a_known_answer() -> None:
    assert answers.read_reply('{"answer": "refuse"}').answer == "refuse"


def test_evidence_must_be_a_quote_found_in_the_cv() -> None:
    cv = "Data analyst, 2020 to 2024. SQL and Excel."
    assert answers.quote_in("data  analyst, 2020 TO 2024", cv)
    assert not answers.quote_in("ten years of SQL", cv)
    assert not answers.quote_in("", cv)
