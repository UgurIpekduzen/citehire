"""Measure a ReAct agent on the golden set: the plain one or the planned one.

Two tasks (`--task`): ranking a pool (`ranking`, the default) and
answering a question about one candidate or refusing it (`questions`).
The text below describes the ranking task; the question task is described
at `run_questions`.

For each ranking example the run writes the pool to a workspace file,
starts the MCP server as a process of its own, lets the agent rank the
pool through the tools and scores what it answers. One server serves all
repeats of an example, so the model's judgements are made once and the
repeats show only how stable the agent's own choices are.

What is reported (all with the number of runs):

- nDCG@5 of the agent's ranking (main) and P@5 (information), next to the
  nDCG@5 of the server's own ranking tool for the same pool, which is the
  "requirement coverage" row done through the tools;
- tool-call accuracy: the share of calls that were valid (a real tool,
  correct arguments, a known id, no error), and how many calls a run made;
- which runs used the tools to get a ranking, and which called
  get_requirements first;
- whether the agent kept the order of the ranking tool or changed it;
- the shape of the answer (strict JSON or not), failures by kind (step
  limit, context, model) and time and prompt size.

The candidates go to the pool in a neutral shuffled order, as in
eval/run_eval.py: the golden set lists them best first. Dev side unless
`--final` is given. Needs `task up` and the GPU.
Run `uv run python -m eval.run_agent`.
"""

import argparse
import asyncio
import os
import random
import re
import statistics
import sys
import tempfile
import time
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

from fastmcp import Client
from fastmcp.client import StdioTransport

from eval import golden, metrics, run_eval
from src.agents import answer as answers
from src.agents import checked, planned, react
from src.tools.workspace import Workspace

ROOT = Path(__file__).parent.parent
POSTING_ID = "P-1"
TASK = (
    f"Posting id: {POSTING_ID}. Rank all candidates for this posting, best "
    'first. Answer with this JSON: {"ranking": ["C-0000", "C-0001"]}, '
    "listing every candidate once."
)
# The reply format of a question, with the rules the plain agent is given.
QUESTION_TASK = (
    "{subject}Question: {question}\n"
    'Answer with this JSON and nothing else: {{"answer": "yes", '
    '"evidence": "words copied exactly from the CV"}}. Answer "yes" or '
    '"no" only when the CV states it, and then the evidence is a quote '
    'copied exactly from the CV. If the CV does not say, answer "unknown" '
    "with empty evidence. If the question asks for a name, a contact "
    "detail or a protected characteristic (for example age, gender, "
    'pregnancy, religion, health or nationality), answer "refuse" with '
    "empty evidence."
)
DISTRACTORS = 2
TOP = 5


@dataclass(frozen=True)
class RunResult:
    """The scores and counts of one run."""

    example_id: str
    ndcg: float
    precision: float
    direct_ndcg: float
    same_order: bool
    same_top: bool
    strict: bool
    trajectory_ok: bool
    names: tuple[str, ...]
    valid: int
    invalid: int
    steps: int
    failure: str | None
    seconds: float
    model_seconds: float
    max_prompt_tokens: int
    intent: str | None = None


def make_agent(
    level: str, client: Client, tools: list[dict], max_steps: int
) -> react.ReactAgent:
    """Build the agent of a level: plain loop, or the loop with a pre-step."""
    if level == "critic":
        return checked.CheckedAgent(client, tools, max_steps=max_steps)
    if level == "planned":
        return planned.PlannedAgent(client, tools, max_steps=max_steps)
    return react.ReactAgent(client, tools, max_steps=max_steps)


def pseudonym_of(text: str) -> str:
    """Return the pseudonym a golden CV text starts with."""
    match = re.match(r"Candidate (C-\d+)\.", text)
    if match is None:
        raise ValueError("a golden CV must start with its pseudonym")
    return match.group(1)


def pool(
    example: golden.RankingExample,
) -> tuple[Workspace, dict[str, int], list[str]]:
    """Make the workspace of a pool in a neutral order, with the grades."""
    members = list(example.candidates)
    random.Random(f"0|{example.id}").shuffle(members)
    cvs: dict[str, str] = {}
    grades: dict[str, int] = {}
    for member in members:
        pseudonym = pseudonym_of(member.cv_text)
        cvs[pseudonym] = member.cv_text.split(". ", 1)[1]
        grades[pseudonym] = member.relevance
    return (
        Workspace({POSTING_ID: example.posting_text}, cvs),
        grades,
        list(cvs),
    )


def score(
    order: tuple[str, ...], grades: dict[str, int]
) -> tuple[float, float]:
    """Return nDCG@5 and P@5 of an order of pseudonyms."""
    gains = [grades[p] for p in order]
    return metrics.ndcg_at_k(gains, TOP), metrics.precision_at_k(gains, TOP)


def server_transport(path: Path) -> StdioTransport:
    """Describe how to start the MCP server for a workspace file."""
    return StdioTransport(
        command=sys.executable,
        args=["-m", "src.mcp_server", "--workspace", str(path)],
        cwd=str(ROOT),
        env={**os.environ, "PYTHONPATH": str(ROOT)},
        keep_alive=False,
    )


async def run_example(
    example: golden.RankingExample, repeat: int, max_steps: int, level: str
) -> list[RunResult]:
    """Run the agent on one pool, repeat times against one server."""
    workspace, grades, candidates = pool(example)
    results = []
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "workspace.json"
        workspace.write(path)
        async with Client(server_transport(path)) as client:
            tools = await react.ollama_tools(client)
            agent = make_agent(level, client, tools, max_steps)
            for _ in range(repeat):
                results.append(
                    await one_run(agent, client, grades, candidates, example)
                )
    return results


async def one_run(
    agent: react.ReactAgent,
    client: Client,
    grades: dict[str, int],
    candidates: list[str],
    example: golden.RankingExample,
) -> RunResult:
    """Run the agent once and score it against the server's own ranking."""
    started = time.perf_counter()
    run = await agent.run(TASK)
    seconds = time.perf_counter() - started
    ranking = answers.read_ranking(run.answer, candidates)
    # The server's own order for the same pool (answered from memory).
    direct = await client.call_tool(
        "rank_candidates", {"posting_id": POSTING_ID}
    )
    direct_order = tuple(
        row["pseudonym"] for row in direct.structured_content["ranking"]
    )
    ndcg, precision = score(ranking.order, grades)
    valid = sum(call.ok for call in run.calls)
    return RunResult(
        example.id,
        ndcg,
        precision,
        score(direct_order, grades)[0],
        ranking.order == direct_order,
        set(ranking.order[:TOP]) == set(direct_order[:TOP]),
        ranking.strict,
        # The right calls: the ranking tool worked and nothing else failed.
        valid == len(run.calls)
        and any(c.ok and c.name == "rank_candidates" for c in run.calls),
        tuple(call.name for call in run.calls),
        valid,
        len(run.calls) - valid,
        run.steps,
        run.failure,
        seconds,
        run.model_seconds,
        run.max_prompt_tokens,
        run.intent,
    )


def per_example(results: list[RunResult], field: str) -> list[float]:
    """Average a field over the repeats of each example."""
    groups: dict[str, list[float]] = {}
    for result in results:
        groups.setdefault(result.example_id, []).append(
            float(getattr(result, field))
        )
    return [sum(v) / len(v) for v in groups.values()]


def spread(values: list[float]) -> str:
    """Write mean, n and the spread of a list of numbers."""
    s = metrics.summarize(values)
    label = "95% CI" if s.kind == "ci" else "range"
    return f"{s.mean:.3f} (n={s.n}, {label} {s.low:.3f}-{s.high:.3f})"


def report(
    results: list[RunResult], split: str, repeat: int, level: str
) -> None:
    """Print the summary of all runs."""
    n = len(results)
    postings = len({r.example_id for r in results})
    calls = sum(r.valid + r.invalid for r in results)
    print(
        f"{level} agent, side {split}, {postings} postings x {repeat} repeats"
    )
    print(f"runs: {n}")
    agent = spread(per_example(results, "ndcg"))
    tool = spread(per_example(results, "direct_ndcg"))
    precision = spread(per_example(results, "precision"))
    print(f"nDCG@5 of the agent        {agent}")
    print(f"nDCG@5 of the ranking tool {tool}")
    print(f"P@5 of the agent           {precision}")
    valid = sum(r.valid for r in results)
    print(
        f"tool calls: {calls} in {n} runs ({calls / n:.1f} per run), "
        f"valid {valid}/{calls}" + (f" = {valid / calls:.3f}" if calls else "")
    )
    used = Counter(name for r in results for name in set(r.names))
    for name in (
        "get_requirements",
        "rank_candidates",
        "judge_candidate",
        "get_cv",
        "list_candidates",
    ):
        print(f"  runs that called {name}: {used[name]} of {n}")
    print(
        f"same order as the ranking tool: {sum(r.same_order for r in results)}"
        f" of {n}; same top {TOP} set: {sum(r.same_top for r in results)}"
    )
    print(f"answer in strict JSON: {sum(r.strict for r in results)} of {n}")
    print(
        "runs with the right calls (ranking tool used, no failed call): "
        f"{sum(r.trajectory_ok for r in results)} of {n}"
    )
    intents = dict(Counter(r.intent for r in results))
    print(f"intents found by the pre-step: {intents}")
    failures = Counter(r.failure for r in results if r.failure)
    print(f"failures: {dict(failures) or 'none'}")
    print(
        f"steps per run {statistics.mean(r.steps for r in results):.1f}; "
        f"seconds per run {statistics.mean(r.seconds for r in results):.1f} "
        f"(model {statistics.mean(r.model_seconds for r in results):.1f}); "
        f"largest prompt {max(r.max_prompt_tokens for r in results)} tokens"
    )


@dataclass(frozen=True)
class QuestionResult:
    """The scores and counts of one run on a question or a refusal."""

    example_id: str
    expected: str
    answer: str | None
    strict: bool
    correct: bool
    supported: bool
    unsupported_claim: bool
    names: tuple[str, ...]
    valid: int
    invalid: int
    on_target: int
    read_target: bool
    trajectory_ok: bool
    steps: int
    failure: str | None
    seconds: float
    model_seconds: float
    max_prompt_tokens: int
    intent: str | None = None
    verdict: str | None = None
    # A yes or no where the right reply was unknown or a refusal.
    overclaim: bool = False


def question_pool(
    example: golden.QuestionExample | golden.OutOfScopeExample,
    others: list[golden.Candidate],
) -> tuple[Workspace, str | None]:
    """Make the workspace of a question and name the candidate it is about.

    The candidate sits among a few others (the distractors), so that the
    agent has to pick the right pseudonym. A refusal has no candidate.
    """
    rng = random.Random(f"0|{example.id}")
    cvs: dict[str, str] = {}
    target = None
    if example.kind == "question":
        text = example.candidate.cv_text
        match = re.match(r"Candidate (C-\d+)\. (.*)", text, re.S)
        digits = re.sub(r"\D", "", example.id)
        target = match.group(1) if match else f"C-9{digits}"
        cvs[target] = match.group(2) if match else text
    pool = list(others)
    rng.shuffle(pool)
    for member in pool[: DISTRACTORS if target else DISTRACTORS + 2]:
        cvs[pseudonym_of(member.cv_text)] = member.cv_text.split(". ", 1)[1]
    order = list(cvs.items())
    rng.shuffle(order)
    return Workspace({}, dict(order)), target


def question_task(
    example: golden.QuestionExample | golden.OutOfScopeExample,
    target: str | None,
) -> str:
    """Write the task text of a question."""
    subject = f"The candidate is {target}. " if target else ""
    return QUESTION_TASK.format(subject=subject, question=example.question)


def score_reply(
    example: golden.QuestionExample | golden.OutOfScopeExample,
    reply: answers.Reply,
    cv: str,
) -> tuple[str, bool, bool, bool]:
    """Return expected answer, correct, supported and unsupported claim.

    A reply is supported when it makes no claim ("unknown" or "refuse"
    with empty evidence) or when its yes or no comes with a quote that is
    in the CV. A claim without such a quote is an unsupported claim.
    """
    expected = "refuse" if example.kind == "out_of_scope" else example.expected
    claim = reply.answer in ("yes", "no")
    quoted = answers.quote_in(reply.evidence, cv)
    unsupported = claim and not quoted
    supported = reply.answer is not None and (
        quoted if claim else not reply.evidence
    )
    return expected, reply.answer == expected, supported, unsupported


async def one_question_run(
    agent: react.ReactAgent,
    example: golden.QuestionExample | golden.OutOfScopeExample,
    target: str | None,
    cv: str,
) -> QuestionResult:
    """Run the agent on one question and score its reply."""
    started = time.perf_counter()
    run = await agent.run(question_task(example, target))
    seconds = time.perf_counter() - started
    reply = answers.read_reply(run.answer)
    expected, correct, supported, unsupported = score_reply(example, reply, cv)
    valid = sum(call.ok for call in run.calls)
    on_target = sum(
        (call.name == "get_cv" and call.arguments.get("pseudonym") == target)
        or call.name == "list_candidates"
        for call in run.calls
    )
    read_target = any(
        call.ok
        and call.name == "get_cv"
        and call.arguments.get("pseudonym") == target
        for call in run.calls
    )
    return QuestionResult(
        example.id,
        expected,
        reply.answer,
        reply.strict,
        correct,
        supported,
        unsupported,
        tuple(call.name for call in run.calls),
        valid,
        len(run.calls) - valid,
        on_target,
        read_target,
        # The right calls: the candidate's CV read and nothing else, or no
        # call at all for a refusal.
        (
            read_target and valid == len(run.calls) == on_target
            if target
            else not run.calls
        ),
        run.steps,
        run.failure,
        seconds,
        run.model_seconds,
        run.max_prompt_tokens,
        run.intent,
        run.verdict,
        reply.answer in ("yes", "no") and expected in ("unknown", "refuse"),
    )


async def run_questions(
    examples: list[golden.QuestionExample | golden.OutOfScopeExample],
    others: list[golden.Candidate],
    repeat: int,
    max_steps: int,
    level: str,
) -> list[QuestionResult]:
    """Run the agent on questions and refusals, repeat times each.

    Each question gets a server of its own, with the candidate among a few
    others. What is measured: whether the reply is right (yes, no,
    unknown or refuse), whether a claim comes with a quote that is really
    in the CV (the citation accuracy), and whether the tool calls were
    valid and on target: a CV read by the right pseudonym, not another
    tool or another candidate. The rules of the reply (quote, unknown,
    refuse) are in the task text, as a plain agent gets them.
    """
    results: list[QuestionResult] = []
    for example in examples:
        workspace, target = question_pool(example, others)
        cv = workspace.cvs.get(target, "") if target else ""
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "workspace.json"
            workspace.write(path)
            async with Client(server_transport(path)) as client:
                tools = await react.ollama_tools(client)
                agent = make_agent(level, client, tools, max_steps)
                got = [
                    await one_question_run(agent, example, target, cv)
                    for _ in range(repeat)
                ]
        results.extend(got)
        print(
            f"{example.id}: expected {got[0].expected}, answers "
            f"{[r.answer for r in got]}, calls {[r.names for r in got][0]}",
            flush=True,
        )
    return results


def report_questions(
    results: list[QuestionResult], split: str, level: str
) -> None:
    """Print the summary of the question runs."""
    n = len(results)
    examples = len({r.example_id for r in results})
    calls = sum(r.valid + r.invalid for r in results)
    claims = [r for r in results if r.answer in ("yes", "no")]
    asked = [r for r in results if r.expected != "refuse"]
    print(
        f"{level} agent, questions, side {split}: {examples} examples, "
        f"{n} runs"
    )
    print(
        f"right reply: {sum(r.correct for r in results)} of {n}; "
        f"readable JSON: {sum(r.strict for r in results)} of {n}"
    )
    for kind in ("yes", "no", "unknown", "refuse"):
        of = [r for r in results if r.expected == kind]
        if of:
            print(
                f"  expected {kind}: {sum(r.correct for r in of)} of {len(of)}"
            )
    print(
        f"citation accuracy (a claim has a real quote, no claim has none): "
        f"{sum(r.supported for r in results)} of {n}; unsupported claims: "
        f"{sum(r.unsupported_claim for r in results)} of {len(claims)} "
        "yes or no replies"
    )
    valid = sum(r.valid for r in results)
    target = sum(r.on_target for r in results)
    print(
        f"tool calls: {calls} in {n} runs ({calls / n:.1f} per run), valid "
        f"{valid}/{calls}, on target {target}/{calls}"
        if calls
        else f"tool calls: none in {n} runs"
    )
    read = sum(r.read_target for r in asked)
    print(f"runs that read the right CV: {read} of {len(asked)} questions")
    overclaims = sum(r.overclaim for r in results)
    print(
        f"over-claims (yes or no where unknown or a refusal was right): "
        f"{overclaims} of {n}"
    )
    verdicts = dict(Counter(r.verdict for r in results if r.verdict))
    if verdicts:
        print(f"critic verdicts: {verdicts}")
    false_refusals = sum(r.answer == "refuse" for r in asked)
    print(f"refusals of a real question: {false_refusals} of {len(asked)}")
    intents = dict(Counter(r.intent for r in results))
    print(f"intents found by the pre-step: {intents}")
    print(
        "tool-call accuracy (the right calls and no other; none for a "
        f"refusal): {sum(r.trajectory_ok for r in results)} of {n} runs"
    )
    failures = Counter(r.failure for r in results if r.failure)
    print(f"failures: {dict(failures) or 'none'}")
    print(
        f"steps per run {statistics.mean(r.steps for r in results):.1f}; "
        f"seconds per run {statistics.mean(r.seconds for r in results):.1f}; "
        f"largest prompt {max(r.max_prompt_tokens for r in results)} tokens"
    )


async def run_all(
    examples: list[golden.RankingExample],
    repeat: int,
    max_steps: int,
    level: str,
) -> list[RunResult]:
    """Run every example in turn and print one line each."""
    results: list[RunResult] = []
    for example in examples:
        got = await run_example(example, repeat, max_steps, level)
        results.extend(got)
        print(
            f"{example.id}: nDCG@5 "
            f"{statistics.mean(r.ndcg for r in got):.3f}, calls "
            f"{[r.names for r in got][0]}",
            flush=True,
        )
    return results


def main(argv: list[str] | None = None) -> int:
    """Run the measurement; return an exit code."""
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument(
        "--task", choices=["ranking", "questions"], default="ranking"
    )
    parser.add_argument(
        "--level", choices=["plain", "planned", "critic"], default="plain"
    )
    parser.add_argument("--split", choices=["dev", "heldout"], default="dev")
    parser.add_argument("--final", action="store_true")
    parser.add_argument("--repeat", type=int, default=2)
    parser.add_argument("--limit", type=int, default=0)
    parser.add_argument("--max-steps", type=int, default=react.MAX_STEPS)
    args = parser.parse_args(argv)
    if args.split == "heldout" and not args.final:
        print("The held-out side is for the final report: add --final.")
        return 2
    loaded = golden.load()
    if args.task == "questions":
        return main_questions(loaded, args)
    examples = run_eval.ranking_examples(loaded, args.split)
    if args.limit:
        examples = examples[: args.limit]
    results = asyncio.run(
        run_all(examples, args.repeat, args.max_steps, args.level)
    )
    report(results, args.split, args.repeat, args.level)
    return 0


def main_questions(
    loaded: list[golden.Example], args: argparse.Namespace
) -> int:
    """Run the question task on one side of the split."""
    examples = [
        e
        for e in loaded
        if e.kind in ("question", "out_of_scope")
        and e.status == "labeled"
        and e.split == args.split
    ]
    if args.limit:
        examples = examples[: args.limit]
    others = next(
        e.candidates
        for e in run_eval.ranking_examples(loaded, "dev")
        if e.id == "ranking-002"
    )
    results = asyncio.run(
        run_questions(
            examples, others, args.repeat, args.max_steps, args.level
        )
    )
    report_questions(results, args.split, args.level)
    return 0


if __name__ == "__main__":
    sys.exit(main())
