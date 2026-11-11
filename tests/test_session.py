import asyncio
import json
import os

import pytest

from src.agents import session
from tests.test_critic import Critic, reply, verdict_of
from tests.test_planned_agent import Loop, Router, routed
from tests.test_react_agent import final, tool_call

CVS = {
    "C-1": "Software engineer. Python and SQL for five years.",
    "C-2": "Gardener with years of experience.",
}


def test_the_tool_server_gets_no_secret_from_the_environment(
    tmp_path, monkeypatch: pytest.MonkeyPatch
) -> None:
    for name in (
        "IDENTITY_DB_KEY",
        "API_TOKEN",
        "EVAL_OPENAI_API_KEY",
        "EVAL_GEMINI_API_KEY",
        "SMTP_HOST",
    ):
        monkeypatch.setenv(name, "secret-value")
    transport = session.server_transport(tmp_path / "w.json")
    env = transport.env
    assert "secret-value" not in env.values()
    assert set(env) <= {*session.SERVER_ENV_VARIABLES, "PYTHONPATH"}
    assert env["PATH"] == os.environ["PATH"]


def test_a_question_runs_through_a_real_tool_server_and_the_critic() -> None:
    quote = "Python and SQL for five years"
    loop = Loop(
        tool_call("get_cv", pseudonym="C-1"), final(reply("yes", quote))
    )
    answer = asyncio.run(
        session.ask(
            CVS,
            "C-1",
            "Does the candidate know Python?",
            chat=loop,
            classify_chat=Router(routed("question")),
            critic_chat=Critic(verdict_of(True)),
        )
    )
    assert (answer.answer, answer.evidence) == ("yes", quote)
    # The agent read the CV through the server it started.
    assert "five years" in json.dumps(loop.messages[-1])


def test_a_claim_the_critic_does_not_accept_comes_back_as_unknown() -> None:
    loop = Loop(
        tool_call("get_cv", pseudonym="C-1"),
        final(reply("yes", "Software engineer.")),
    )
    answer = asyncio.run(
        session.ask(
            CVS,
            "C-1",
            "Does the candidate have a degree?",
            chat=loop,
            classify_chat=Router(routed("question")),
            critic_chat=Critic(verdict_of(False)),
        )
    )
    assert (answer.answer, answer.evidence) == ("unknown", "")


def test_a_ranking_run_reports_what_the_agent_did() -> None:
    loop = Loop(
        tool_call("list_candidates"),
        final(json.dumps({"ranking": ["C-2", "C-1"]})),
    )
    run = asyncio.run(
        session.rank(
            {"P-1": "Need Python."},
            CVS,
            "P-1",
            chat=loop,
            classify_chat=Router(routed("rank")),
        )
    )
    assert run.order == ("C-2", "C-1") and run.strict
    assert run.tools == ("list_candidates",) and run.intent == "rank"
    assert run.failure is None
