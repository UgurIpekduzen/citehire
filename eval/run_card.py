"""Measure the candidate card and the quoted answers (CITE-193).

Two parts, both on the dev side unless `--final` is given:

- cards: for every ranking example the card of every candidate is built
  from real model judgements (with the judgement critic), and each claim on
  it is checked against the CV: a status other than "unknown" must carry a
  quote that is found word for word in that candidate's CV, and the card
  must agree with the ranking tool (rank and score);
- answers: each question example is asked of its candidate through the
  critic agent and the last gate of src/agents/qa.py. Counted: the right
  answer, a "yes" or "no" without a quote of that candidate's CV (must be
  0), answers the gate had to withhold, and time.

What this does not measure: the quality of the answers beyond the golden
labels (see run_agent for the agent levels) or the look of the card, which
is the interface's job. Needs `task up` and the GPU.
Run `uv run python -m eval.run_card`.
"""

import argparse
import asyncio
import json
import statistics
import sys
import tempfile
import time
from functools import partial
from pathlib import Path

from fastmcp import Client

from eval import golden, progress, run_agent, run_eval
from src.agents import answer as answers
from src.agents import qa, react
from src.knowledge import requirement_match
from src.tools.toolbox import Toolbox


def measure_cards(examples: list[golden.RankingExample]) -> dict:
    """Build every card of every pool and count what is on them."""
    judge = partial(requirement_match.judge_each, review=True)
    cards = claims = quoted = unlike_ranking = 0
    seconds: list[float] = []
    started = time.monotonic()
    for number, example in enumerate(examples, start=1):
        workspace, _, _ = run_agent.pool(example)
        box = Toolbox(workspace, judge=judge)
        posting = run_agent.POSTING_ID
        started = time.perf_counter()
        ranking = {
            row["pseudonym"]: row
            for row in box.rank_candidates(posting)["ranking"]
        }
        seconds.append(time.perf_counter() - started)
        progress.show("cards", number, len(examples), started)
        for pseudonym, cv in workspace.cvs.items():
            card = box.candidate_card(posting, pseudonym)
            cards += 1
            row = ranking[pseudonym]
            unlike_ranking += (card["rank"], card["score"]) != (
                row["rank"],
                row["score"],
            )
            for item in card["items"]:
                if item["status"] == "unknown":
                    continue
                claims += 1
                quoted += answers.quote_in(item["quote"], cv)
    return {
        "pools": len(examples),
        "cards": cards,
        "claims": claims,
        "quoted": quoted,
        "unlike_ranking": unlike_ranking,
        "seconds_per_pool": statistics.mean(seconds),
    }


async def measure_answers(
    examples: list, others: list, repeat: int, max_steps: int
) -> list[dict]:
    """Ask every question through qa.ask and keep what came back."""
    rows = []
    for example in examples:
        workspace, target = run_agent.question_pool(example, others)
        if target is None:
            continue
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "workspace.json"
            workspace.write(path)
            async with Client(run_agent.server_transport(path)) as client:
                tools = await react.ollama_tools(client)
                agent = run_agent.make_agent(
                    "critic", client, tools, max_steps
                )
                for _ in range(repeat):
                    started = time.perf_counter()
                    got = await qa.ask(
                        agent, workspace.cvs, target, example.question
                    )
                    rows.append(
                        {
                            "id": example.id,
                            "expected": example.expected,
                            "answer": got.answer,
                            "quoted": answers.quote_in(
                                got.evidence, workspace.cvs[target]
                            ),
                            "reason": got.reason,
                            "seconds": time.perf_counter() - started,
                        }
                    )
        print(
            example.id,
            example.expected,
            [r["answer"] for r in rows if r["id"] == example.id],
            flush=True,
        )
    return rows


def report(cards: dict, rows: list[dict], split: str, repeat: int) -> None:
    """Print the two parts."""
    print(f"\ncards, side {split}: {cards['pools']} pools")
    print(
        f"cards built {cards['cards']}; claims (status other than unknown) "
        f"{cards['claims']}, with a quote found in the CV {cards['quoted']}"
    )
    print(
        f"cards that disagree with the ranking tool: {cards['unlike_ranking']}"
        f"; seconds to judge and rank a pool: {cards['seconds_per_pool']:.1f}"
    )
    claims = [r for r in rows if r["answer"] in ("yes", "no")]
    print(f"\nanswers, side {split}: {len(rows)} runs, repeat {repeat}")
    print(
        f"right: {sum(r['answer'] == r['expected'] for r in rows)} of "
        f"{len(rows)}; yes or no: {len(claims)}, with a quote of that "
        f"candidate's CV: {sum(r['quoted'] for r in claims)}"
    )
    print(
        "withheld by the gate: "
        f"{sum(bool(r['reason']) and 'CV' in r['reason'] for r in rows)}"
        f"; seconds per answer: "
        f"{statistics.mean(r['seconds'] for r in rows):.1f}"
    )
    print("reasons:", json.dumps(sorted({r["reason"] or "-" for r in rows})))


def main(argv: list[str] | None = None) -> int:
    """Run both parts."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--split", choices=["dev", "heldout"], default="dev")
    parser.add_argument("--final", action="store_true")
    parser.add_argument("--repeat", type=int, default=3)
    parser.add_argument("--max-steps", type=int, default=react.MAX_STEPS)
    args = parser.parse_args(argv)
    if args.split == "heldout" and not args.final:
        print("The held-out side is for the final report: add --final.")
        return 2
    loaded = golden.load()
    pools = run_eval.ranking_examples(loaded, args.split)
    questions = [
        e
        for e in loaded
        if e.kind == "question"
        and e.status == "labeled"
        and e.split == args.split
    ]
    others = next(
        e.candidates
        for e in run_eval.ranking_examples(loaded, "dev")
        if e.id == "ranking-002"
    )
    cards = measure_cards(pools)
    rows = asyncio.run(
        measure_answers(questions, others, args.repeat, args.max_steps)
    )
    report(cards, rows, args.split, args.repeat)
    return 0


if __name__ == "__main__":
    sys.exit(main())
