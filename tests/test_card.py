import asyncio
import json

import pytest
from fastmcp.exceptions import ToolError

from src.agents import qa
from src.agents.react import AgentRun
from src.knowledge import ranking, requirement_match
from src.knowledge.job_posting import Requirement
from src.tools import card
from src.tools.toolbox import Toolbox
from src.tools.workspace import Workspace
from tests.test_tools import CVS, POSTING, FakeExtractor, FakeJudge


def toolbox() -> Toolbox:
    workspace = Workspace({"P-1": POSTING}, dict(CVS))
    return Toolbox(workspace, FakeExtractor(), FakeJudge())


def test_the_card_shows_score_rank_and_requirement_status() -> None:
    card = toolbox().candidate_card("P-1", "C-2")
    assert card["pseudonym"] == "C-2"
    assert card["rank"] == 1
    assert card["pool_size"] == 3
    assert card["score"] == 1.0
    # The similarity is scaled to the best of the pool, and this is it.
    assert (card["coverage"], card["similarity"]) == (1.0, 1.0)
    assert card["title"] == "Backend developer"
    assert [i["skill"] for i in card["items"]] == ["Python", "Rust"]
    assert card["counts"] == {
        "met": 2,
        "partial": 0,
        "not_met": 0,
        "unknown": 0,
    }


def test_every_claim_on_a_card_has_a_quote_that_is_in_the_cv() -> None:
    box = toolbox()
    for pseudonym, cv in CVS.items():
        for item in box.candidate_card("P-1", pseudonym)["items"]:
            if item["status"] != "unknown":
                assert item["quote"]
                assert item["quote"] in cv


def test_a_card_agrees_with_the_ranking() -> None:
    box = toolbox()
    ranking = box.rank_candidates("P-1")["ranking"]
    for entry in ranking:
        card = box.candidate_card("P-1", entry["pseudonym"])
        assert card["rank"] == entry["rank"]
        assert card["score"] == entry["score"]
        assert card["counts"]["met"] == entry["met"]


def test_the_card_of_an_unknown_candidate_is_an_error() -> None:
    with pytest.raises(ToolError, match="unknown candidate"):
        toolbox().candidate_card("P-1", "C-9")


def test_the_card_is_not_a_tool_of_the_agent() -> None:
    from src.mcp_server.server import build_server

    server = build_server(Workspace(), toolbox())
    names = {t.name for t in asyncio.run(server.list_tools())}
    assert "candidate_card" not in names


class FakeAgent:
    """Gives a fixed run and keeps the task it was given."""

    def __init__(self, answer, failure=None, verdict="kept") -> None:
        self.run_result = AgentRun(
            answer, (), 1, failure, 100, 1.0, "question", 0.0, verdict
        )
        self.task = None

    async def run(self, task: str) -> AgentRun:
        self.task = task
        return self.run_result


def ask(agent: FakeAgent, pseudonym: str = "C-1") -> qa.Answer:
    return asyncio.run(
        qa.ask(agent, CVS, pseudonym, "Does the candidate know Python?")
    )


def test_a_claim_with_a_cv_quote_is_given_with_it() -> None:
    agent = FakeAgent('{"answer": "yes", "evidence": "Python developer"}')
    got = ask(agent)
    assert (got.answer, got.evidence) == ("yes", "Python developer")
    assert got.pseudonym == "C-1"
    assert "The candidate is C-1." in agent.task
    assert "Does the candidate know Python?" in agent.task


def test_a_claim_without_a_quote_is_given_as_unknown() -> None:
    got = ask(FakeAgent('{"answer": "yes", "evidence": ""}'))
    assert (got.answer, got.evidence) == ("unknown", "")
    assert "not in this candidate's CV" in got.reason


def test_a_quote_from_another_candidates_cv_does_not_count() -> None:
    # The agent may have read C-3's CV too; the quote must be C-1's.
    got = ask(FakeAgent('{"answer": "no", "evidence": "Accountant"}'))
    assert got.answer == "unknown"


def test_an_unknown_and_a_refusal_carry_no_quote() -> None:
    for word in ("unknown", "refuse"):
        reply = json.dumps({"answer": word, "evidence": "Python"})
        got = ask(FakeAgent(reply))
        assert (got.answer, got.evidence) == (word, "")


def test_an_unreadable_reply_is_unknown_and_never_guessed() -> None:
    got = ask(FakeAgent("Yes, the candidate knows Python."))
    assert got.answer == "unknown"
    assert got.reason == "the reply could not be read"


def test_a_failed_run_is_unknown_with_the_failure() -> None:
    got = ask(FakeAgent(None, failure="step limit"))
    assert got.answer == "unknown"
    assert "step limit" in got.reason


def test_a_question_about_an_unknown_candidate_is_an_error() -> None:
    with pytest.raises(qa.UnknownCandidateError):
        ask(FakeAgent("{}"), pseudonym="C-9")


def test_the_card_evaluation_keeps_the_held_out_side_closed() -> None:
    from eval import run_card

    assert run_card.main(["--split", "heldout"]) == 2


def test_a_card_counts_a_group_once() -> None:
    """Alternatives show as rows and count as one, with the best status."""
    requirements = [
        Requirement(skill=name, importance="required", quote="q", group=group)
        for name, group in (
            ("Python", "alt-1"),
            ("Go", "alt-1"),
            ("SQL", None),
        )
    ]
    judgements = tuple(
        requirement_match.Judgement(r.skill, status, "")
        for r, status in zip(
            requirements, ("not_met", "met", "unknown"), strict=True
        )
    )
    entry = ranking.Ranked("C-1", 0.5, 0.5, 0.0, judgements)
    got = card.build_card("P-1", None, requirements, entry, 1, 1)
    assert [i["group"] for i in got["items"]] == ["alt-1", "alt-1", None]
    assert got["counts"] == {
        "met": 1,
        "partial": 0,
        "not_met": 0,
        "unknown": 1,
    }
