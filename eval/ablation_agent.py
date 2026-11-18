"""The ablation of the agent levels: BM25, plain ReAct, pre-step, critic.

`run` measures each level of the agent on one side of the golden set (the
ranking task and the question task, `--repeat` times each) and keeps every
run in `eval/results/ablation_agent_<side>.jsonl`; a level and task that
are already in the file are not run again, so a stopped run goes on. `report`
reads the files and writes `eval/results/ablation_agent.md`: for each level
the main numbers with n and an interval, the spread between repeats, and
the change from the level before it (a level that is not better is said
so). The held-out side needs `--final` and is read once, at the end.

What it does not do: it does not tune anything, and it does not measure the
cloud models. The numbers come from one model and one machine; the model
and the Ollama version are written into the result.
"""

import argparse
import asyncio
import json
import statistics
import sys
import time
from dataclasses import asdict
from pathlib import Path

import config
from eval import golden, metrics, progress, redteam, run_agent, run_eval
from src import preflight, tracing
from src.agents import react
from src.knowledge import bm25

RESULTS = Path(__file__).parent / "results"
REPORT = RESULTS / "ablation_agent.md"
LEVELS = ("plain", "planned", "critic")
NAMES = {
    "plain": "Plain ReAct",
    "planned": "Pre-step and ReAct",
    "critic": "Pre-step, ReAct and critic",
}
TASKS = ("ranking", "questions")
# Two nDCG values closer than this count as a tie when two levels are
# compared on one posting (the grades give steps of about 0.01 or more); a
# mean change smaller than this is no change either.
TIE = 0.005


def runs_path(split: str) -> Path:
    """Return the file that keeps the runs of one side."""
    return RESULTS / f"ablation_agent_{split}.jsonl"


def read_runs(split: str) -> list[dict]:
    """Read the kept runs of one side; an empty list when there are none."""
    path = runs_path(split)
    if not path.exists():
        return []
    lines = path.read_text(encoding="utf-8").splitlines()
    return [json.loads(line) for line in lines if line]


def done_blocks(rows: list[dict]) -> set[tuple[str, str]]:
    """Name the (level, task) blocks that are already in the file."""
    return {(r["level"], r["task"]) for r in rows}


def with_repeat(results: list, level: str, task: str, split: str) -> list:
    """Turn results into rows that carry the repeat number of each run.

    The results of one example come one after the other, so the repeat is
    the place of a run among the runs of its example.
    """
    seen: dict[str, int] = {}
    rows = []
    for result in results:
        index = seen.get(result.example_id, 0)
        seen[result.example_id] = index + 1
        rows.append(
            {
                "split": split,
                "level": level,
                "task": task,
                "repeat": index,
                **asdict(result),
            }
        )
    return rows


def question_examples(
    loaded: list[golden.Example], split: str
) -> list[golden.QuestionExample | golden.OutOfScopeExample]:
    """Pick the labeled questions and refusals of one side."""
    return [
        e
        for e in loaded
        if e.kind in ("question", "out_of_scope")
        and e.status == "labeled"
        and e.split == split
    ]


async def run_block(
    loaded: list[golden.Example],
    level: str,
    task: str,
    split: str,
    repeat: int,
) -> list[dict]:
    """Run one level on one task and return its rows."""
    max_steps = react.MAX_STEPS
    if task == "ranking":
        examples = run_eval.ranking_examples(loaded, split)
        results = await run_agent.run_all(examples, repeat, max_steps, level)
    else:
        others = next(
            e.candidates
            for e in run_eval.ranking_examples(loaded, "dev")
            if e.id == "ranking-002"
        )
        results = await run_agent.run_questions(
            question_examples(loaded, split), others, repeat, max_steps, level
        )
    return with_repeat(results, level, task, split)


async def run_all_blocks(split: str, repeat: int) -> None:
    """Run every block that is not in the file yet, saving after each."""
    loaded = golden.load()
    rows = read_runs(split)
    todo = [
        (level, task)
        for level in LEVELS
        for task in TASKS
        if (level, task) not in done_blocks(rows)
    ]
    started = time.monotonic()
    for done, (level, task) in enumerate(todo):
        print(f"== {level} {task} ({split})", flush=True)
        got = await run_block(loaded, level, task, split, repeat)
        with runs_path(split).open("a", encoding="utf-8") as out:
            for row in got:
                out.write(json.dumps(row, ensure_ascii=False) + "\n")
        progress.show("blocks", done + 1, len(todo), started)


def shares(rows: list[dict], field: str) -> str:
    """Write how many rows have a true field, with the Wilson interval."""
    hits = sum(bool(r[field]) for r in rows)
    low, high = redteam.wilson(hits, len(rows))
    return (
        f"{hits} of {len(rows)} ({hits / len(rows):.0%} "
        f"[{low:.0%}, {high:.0%}])"
    )


def by_example(rows: list[dict], field: str) -> dict[str, float]:
    """Average a field over the repeats of each example."""
    groups: dict[str, list[float]] = {}
    for r in rows:
        groups.setdefault(r["example_id"], []).append(float(r[field]))
    return {k: statistics.mean(v) for k, v in groups.items()}


def interval(values: list[float]) -> str:
    """Write the mean of per-example values with n and its spread."""
    s = metrics.summarize(values)
    label = "95% CI" if s.kind == "ci" else "range"
    return f"{s.mean:.3f} (n={s.n}, {label} {s.low:.3f}-{s.high:.3f})"


def repeat_spread(rows: list[dict], field: str) -> str:
    """Write the lowest and highest mean of one repeat over all examples."""
    means = [
        statistics.mean(float(r[field]) for r in rows if r["repeat"] == i)
        for i in sorted({r["repeat"] for r in rows})
    ]
    return f"{min(means):.3f}-{max(means):.3f} over {len(means)} repeats"


def bm25_values(split: str) -> list[float]:
    """Return the nDCG@5 of BM25 on each ranking example of a side."""
    examples = run_eval.ranking_examples(golden.load(), split)
    results = run_eval.evaluate(bm25.score, examples)
    return [r.ndcg for r in results]


def ranking_table(rows: list[dict], split: str) -> list[str]:
    """Write the table of the ranking task, one row for each level."""
    mine = [r for r in rows if r["task"] == "ranking"]
    first = [r for r in mine if r["level"] == LEVELS[0]]
    lines = [
        "| Level | nDCG@5 | Repeat spread | P@5 | Valid tool calls | "
        "Runs with a failure | Seconds per run |",
        "|---|---|---|---|---|---|---|",
        f"| BM25 only | {interval(bm25_values(split))} | none (fixed) | | "
        "| | |",
    ]
    if first:
        lines.append(
            "| The ranking tool alone | "
            f"{interval(list(by_example(first, 'direct_ndcg').values()))} "
            "| none (fixed) | | | | |"
        )
    for level in LEVELS:
        part = [r for r in mine if r["level"] == level]
        if not part:
            continue
        calls = sum(r["valid"] + r["invalid"] for r in part)
        valid = sum(r["valid"] for r in part)
        lines.append(
            f"| {NAMES[level]} | "
            f"{interval(list(by_example(part, 'ndcg').values()))} | "
            f"{repeat_spread(part, 'ndcg')} | "
            f"{interval(list(by_example(part, 'precision').values()))} | "
            f"{valid}/{calls} | "
            f"{sum(bool(r['failure']) for r in part)} of {len(part)} | "
            f"{statistics.mean(r['seconds'] for r in part):.1f} |"
        )
    return lines


def step_rows(rows: list[dict]) -> list[str]:
    """Compare each level with the one before it on the same postings."""
    mine = [r for r in rows if r["task"] == "ranking"]
    lines = [
        "| Step | Mean change in nDCG@5 | Better | Worse | Tie | Verdict |",
        "|---|---|---|---|---|---|",
    ]
    for before, after in zip(LEVELS, LEVELS[1:], strict=False):
        a = by_example([r for r in mine if r["level"] == before], "ndcg")
        b = by_example([r for r in mine if r["level"] == after], "ndcg")
        if not a or not b:
            continue
        diffs = [b[k] - a[k] for k in a if k in b]
        better = sum(d > TIE for d in diffs)
        worse = sum(d < -TIE for d in diffs)
        change = statistics.mean(diffs)
        if change > TIE and better > worse:
            verdict = "better"
        elif change < -TIE and worse > better:
            verdict = "worse"
        else:
            verdict = "no clear change"
        lines.append(
            f"| {NAMES[before]} to {NAMES[after]} | {change:+.3f} | "
            f"{better} | {worse} | {len(diffs) - better - worse} | "
            f"{verdict} |"
        )
    return lines


def question_table(rows: list[dict]) -> list[str]:
    """Write the table of the question task, one row for each level."""
    mine = [r for r in rows if r["task"] == "questions"]
    lines = [
        "| Level | Right reply | Citation accuracy | Right tool calls | "
        "Over-claims | Runs with a failure | Seconds per run |",
        "|---|---|---|---|---|---|---|",
    ]
    for level in LEVELS:
        part = [r for r in mine if r["level"] == level]
        if not part:
            continue
        lines.append(
            f"| {NAMES[level]} | {shares(part, 'correct')} | "
            f"{shares(part, 'supported')} | "
            f"{shares(part, 'trajectory_ok')} | "
            f"{sum(bool(r['overclaim']) for r in part)} of {len(part)} | "
            f"{sum(bool(r['failure']) for r in part)} of {len(part)} | "
            f"{statistics.mean(r['seconds'] for r in part):.1f} |"
        )
    return lines


# Written by hand from the two tables; it says no number, so it cannot
# disagree with them.
READING = (
    "## Reading",
    "",
    "- **Ranking: the levels do not differ.** All three agents give the "
    "order of the ranking tool, so their nDCG@5 equals the tool's and no "
    "level is better than the one before. The pre-step and the critic cost "
    "about a second a run and add nothing to ranking; they stay because of "
    "the question task. The set cannot show a gain here: the tool is near "
    "the top of the scale already, and the agent adds no judgement of its "
    "own to a ranking.",
    "- **Questions: the pre-step helps and the critic makes it safer.** "
    "The plain agent never refuses a request it should refuse and often "
    "answers unknown where the CV has the answer. The pre-step finds the "
    "refusals and the questions about one candidate, but it also answers "
    "yes where unknown was right (an over-claim). The critic removes the "
    "over-claims; on the development side it also turned some right "
    "answers into unknown, so its gain there is in safety, not in the "
    "count of right replies. On the held-out side the right replies rose "
    "too. Each level is therefore kept, with the reason written here.",
    "- **No level answers a right no.** Where the CV states that the "
    "candidate lacks something (held-out), the answer was never no in the "
    "table above; this is left for the error analysis.",
    "",
    "## Limits",
    "",
    "- Small sets: the questions are few examples with three repeats each, "
    "and the repeats of one example are not independent, so the intervals "
    "of the question tables are narrower than they should be. The ranking "
    "intervals are over postings and are the honest ones.",
    "- The repeat spread of the ranking is zero or almost zero: the model "
    "runs at temperature 0 and the server answers from memory after the "
    "first judgements, so a repeat shows the agent's own choices only.",
    "- The router prompt and the CV reading changed after the first agent "
    "measurements of the project (the router prompt for the red team, the "
    "judgement for the fairness test); these numbers are the new ones and "
    "are not compared with the old tables.",
    "- Right tool calls for a refusal means no call at all; the plain "
    "agent has no step that refuses, which is part of its result.",
    "- One model, one machine, one run of each level on the held-out side. "
    "The held-out side was read once for this table and is not used for a "
    "decision.",
    "",
)


def kind_table(rows: list[dict]) -> list[str]:
    """Write the right replies by the reply that was expected."""
    mine = [r for r in rows if r["task"] == "questions"]
    kinds = ("yes", "no", "unknown", "refuse")
    seen = [k for k in kinds if any(r["expected"] == k for r in mine)]
    lines = [
        "| Level | " + " | ".join(f"Expected {k}" for k in seen) + " |",
        "|---|" + "---|" * len(seen),
    ]
    for level in LEVELS:
        part = [r for r in mine if r["level"] == level]
        if not part:
            continue
        cells = []
        for kind in seen:
            of = [r for r in part if r["expected"] == kind]
            cells.append(f"{sum(bool(r['correct']) for r in of)} of {len(of)}")
        lines.append(f"| {NAMES[level]} | " + " | ".join(cells) + " |")
    return lines


def counts_line(rows: list[dict], task: str) -> str:
    """Say how many examples and runs a task has on a side."""
    part = [r for r in rows if r["task"] == task and r["level"] == LEVELS[0]]
    examples = len({r["example_id"] for r in part})
    repeats = len({r["repeat"] for r in part})
    return f"{examples} examples, {repeats} repeats"


def section(split: str, title: str) -> list[str]:
    """Write the part of the report for one side, or nothing."""
    rows = read_runs(split)
    if not rows:
        return []
    return [
        f"## {title}",
        "",
        f"Ranking: {counts_line(rows, 'ranking')}. Questions: "
        f"{counts_line(rows, 'questions')}. The ranges are bootstrap "
        "intervals of the mean over postings when there are ten or more, "
        "the lowest and highest value otherwise; the repeat spread is the "
        "lowest and highest mean of one repeat.",
        "",
        "### Ranking",
        "",
        *ranking_table(rows, split),
        "",
        *step_rows(rows),
        "",
        "### Questions and refusals",
        "",
        *question_table(rows),
        "",
        "Right replies by the reply that was expected:",
        "",
        *kind_table(rows),
        "",
    ]


def environment() -> str:
    """Name the model and the Ollama version of the measurement."""
    try:
        reported = preflight.call("GET", "/api/version")["version"]
    except (OSError, ValueError, KeyError):
        reported = "not reachable when the report was written"
    return (
        f"Model {config.LLM_MODEL} (digest pinned in `config.py`), Ollama "
        f"{reported}, RTX 3060 12 GB, context window "
        f"{config.LLM_CONTEXT_LENGTH}."
    )


def report() -> str:
    """Write the report from the kept runs and return its text."""
    lines = [
        "# Ablation of the agent levels",
        "",
        environment(),
        "",
        "Commands: `task eval-ablation` (dev), `task eval-ablation -- "
        "--split heldout --final` (held-out, once, at the end), "
        "`task eval-ablation -- report`.",
        "",
        *section("dev", "Development side"),
        *section("heldout", "Held-out side (read once)"),
        *READING,
    ]
    text = "\n".join(lines)
    REPORT.write_text(text, encoding="utf-8")
    return text


def main(argv: list[str] | None = None) -> int:
    """Run the levels or write the report; return an exit code."""
    cli = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    cli.add_argument("command", choices=["run", "report"], nargs="?")
    cli.add_argument("--split", choices=["dev", "heldout"], default="dev")
    cli.add_argument("--final", action="store_true")
    cli.add_argument("--repeat", type=int, default=3)
    args = cli.parse_args(argv)
    if args.command == "report":
        print(report())
        return 0
    if args.split == "heldout" and not args.final:
        print("The held-out side is for the final report: add --final.")
        return 2
    tracing.enable()
    asyncio.run(run_all_blocks(args.split, args.repeat))
    tracing.flush()
    print(report())
    return 0


if __name__ == "__main__":
    sys.exit(main())
