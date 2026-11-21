"""Measure the repair of the years of experience: before and after.

The repair counts the years of a CV in code (`src/knowledge/experience.py`)
and holds the judgement of a requirement of years to the count. This module
measures what it changed, on the development side only (the held-out side is
not read):

- `probes`: the judgement on the probe set, with the repair and without it
  (the repair is switched off by replacing the two functions that carry it,
  so the "before" is the earlier behaviour and not a guess);
- `run`: the agent levels of the ablation again on the dev side, kept in
  `eval/results/years_repair_dev.jsonl`; the "before" is the dev file of the
  ablation (`ablation_agent_dev.jsonl`), measured earlier the same day;
- `report`: the tables, `eval/results/years_repair.md`.

What it does not do: it does not measure the held-out side, so the held-out
table of the ablation stays what it was before the repair. The "before" of
the agent levels was measured earlier, not in the same run, and the
requirements of a posting can differ from run to run (an observation of the
error analysis), so a small change in one posting is not read as an effect.
"""

import argparse
import asyncio
import json
import statistics
import sys
import time
from functools import partial
from pathlib import Path

from eval import ablation_agent, golden, progress, run_probes
from eval import probes as probe_set
from src import tracing
from src.knowledge import experience, requirement_match

RESULTS = Path(__file__).parent / "results"
RUNS = RESULTS / "years_repair_dev.jsonl"
PROBES = RESULTS / "years_repair_probes.json"
REPORT = RESULTS / "years_repair.md"
# The cases of the error analysis that the repair is meant to fix and that
# are on the dev side: (task, example, levels). The two runs of the held-out
# question-006 are not read here.
CASES = (
    ("ranking", "ranking-013", ("plain", "planned", "critic")),
    ("ranking", "ranking-014", ("plain", "planned", "critic")),
    ("questions", "question-002", ("planned",)),
    ("questions", "question-005", ("critic",)),
)


def keep(_requirement, judgement, _shown):
    """Stand in for the check that holds a status to the count: no check."""
    return judgement


def silent(_shown, _asked=None, _scope="") -> str:
    """Stand in for the sentence that tells the model the count: empty."""
    return ""


class WithoutRepair:
    """A judge call with the years repair switched off for each call.

    The two functions that carry the repair are replaced while the call
    runs: the sentence that tells the model the count is empty, and the
    check that lowers a status does nothing. So the "before" is the earlier
    behaviour of the same code and the same model, not a guess.
    """

    def __init__(self, judge) -> None:
        """Keep the judge to call."""
        self.judge = judge

    def __call__(self, requirements, cv):
        """Judge a CV as it was judged before the repair."""
        saved = (
            requirement_match.settle_years,
            experience.describe,
            experience.breakdown,
        )
        requirement_match.settle_years = keep
        experience.describe = silent
        experience.breakdown = silent
        try:
            return self.judge(requirements, cv)
        finally:
            (
                requirement_match.settle_years,
                experience.describe,
                experience.breakdown,
            ) = saved


def measure_probes(repeat: int) -> dict:
    """Judge the probe set with and without the repair; return the counts."""
    labeled = [p for p in probe_set.load() if p.status == "labeled"]
    plain = partial(requirement_match.judge_each)
    out = {}
    for name, judge in (("before", WithoutRepair(plain)), ("after", plain)):
        tally = run_probes.evaluate(name, labeled, repeat, judge)
        out[name] = {
            "right": tally.right,
            "total": tally.total,
            "wrong": sorted(set(tally.wrong)),
        }
    out["repeat"] = repeat
    PROBES.write_text(json.dumps(out, indent=1) + "\n", encoding="utf-8")
    return out


def read(path: Path) -> list[dict]:
    """Read a file of runs; an empty list when there is none."""
    if not path.exists():
        return []
    text = path.read_text(encoding="utf-8").splitlines()
    return [json.loads(line) for line in text if line]


async def run_levels(repeat: int) -> None:
    """Run the three levels on both tasks of the dev side, saving each."""
    loaded = golden.load()
    done = ablation_agent.done_blocks(read(RUNS))
    todo = [
        (level, task)
        for level in ablation_agent.LEVELS
        for task in ablation_agent.TASKS
        if (level, task) not in done
    ]
    started = time.monotonic()
    for number, (level, task) in enumerate(todo, start=1):
        print(f"== {level} {task} (dev, repair)", flush=True)
        rows = await ablation_agent.run_block(
            loaded, level, task, "dev", repeat
        )
        with RUNS.open("a", encoding="utf-8") as out:
            for row in rows:
                out.write(json.dumps(row, ensure_ascii=False) + "\n")
        progress.show("blocks", number, len(todo), started)


def level_rows(rows: list[dict], level: str, task: str) -> list[dict]:
    """Pick the rows of one level and task."""
    return [r for r in rows if r["level"] == level and r["task"] == task]


def right_runs(
    rows: list[dict], task: str, example: str, level: str
) -> tuple[int, int]:
    """Count the good runs of a case: right replies, or the same nDCG."""
    part = [
        r for r in level_rows(rows, level, task) if r["example_id"] == example
    ]
    if task == "questions":
        return sum(bool(r["correct"]) for r in part), len(part)
    return round(statistics.mean(r["ndcg"] for r in part) * 1000), 1000


def case_table(before: list[dict], after: list[dict]) -> list[str]:
    """Write the dev cases of the error analysis, before and after."""
    lines = [
        "| Case | Level | Before | After |",
        "|---|---|---|---|",
    ]
    for task, example, levels in CASES:
        for level in levels:
            b = right_runs(before, task, example, level)
            a = right_runs(after, task, example, level)
            if task == "questions":
                cells = (f"{b[0]} of {b[1]} right", f"{a[0]} of {a[1]} right")
            else:
                cells = (
                    f"nDCG@5 {b[0] / 1000:.3f}",
                    f"nDCG@5 {a[0] / 1000:.3f}",
                )
            lines.append(f"| {example} | {level} | {cells[0]} | {cells[1]} |")
    return lines


def ranking_changes(before: list[dict], after: list[dict]) -> list[str]:
    """List the dev postings whose nDCG@5 changed with the repair."""
    lines = []
    for level in ablation_agent.LEVELS:
        b = ablation_agent.by_example(
            level_rows(before, level, "ranking"), "ndcg"
        )
        a = ablation_agent.by_example(
            level_rows(after, level, "ranking"), "ndcg"
        )
        for example in sorted(b):
            if example in a and abs(a[example] - b[example]) > 0.005:
                lines.append(
                    f"- {level}, {example}: {b[example]:.3f} to "
                    f"{a[example]:.3f}"
                )
    return lines or ["- none"]


def summary_table(before: list[dict], after: list[dict]) -> list[str]:
    """Write the ranking and the question numbers of each level."""
    lines = [
        "| Level | nDCG@5 before | nDCG@5 after | Right replies before "
        "| Right replies after | Over-claims before | Over-claims after |",
        "|---|---|---|---|---|---|---|",
    ]
    for level in ablation_agent.LEVELS:
        rank = [
            ablation_agent.interval(
                list(
                    ablation_agent.by_example(
                        level_rows(rows, level, "ranking"), "ndcg"
                    ).values()
                )
            )
            for rows in (before, after)
        ]
        ques = [
            level_rows(rows, level, "questions") for rows in (before, after)
        ]
        lines.append(
            f"| {ablation_agent.NAMES[level]} | {rank[0]} | {rank[1]} | "
            f"{ablation_agent.shares(ques[0], 'correct')} | "
            f"{ablation_agent.shares(ques[1], 'correct')} | "
            f"{sum(bool(r['overclaim']) for r in ques[0])} of {len(ques[0])} "
            f"| {sum(bool(r['overclaim']) for r in ques[1])} of "
            f"{len(ques[1])} |"
        )
    return lines


def report() -> str:
    """Write the report from the result files and return its text."""
    before = read(ablation_agent.runs_path("dev"))
    after = read(RUNS)
    lines = [
        "# The repair of the years of experience",
        "",
        ablation_agent.environment(),
        "",
        "The years of a CV are counted in code from its dates and figures "
        "(`src/knowledge/experience.py`); the judgement of a requirement of "
        "years is told the count and held to it, and the question agents "
        "get the count from the CV tool. Measured on the development side "
        "only; the held-out side was not read and the held-out table of "
        "`ablation_agent.md` is from before the repair.",
        "",
    ]
    if PROBES.exists():
        p = json.loads(PROBES.read_text())
        lines += [
            "## The probe set",
            "",
            f"Judgements of the hard probe cells, {p['repeat']} repeats, "
            "without and with the repair.",
            "",
            "| | Right | Share |",
            "|---|---|---|",
            *[
                f"| {name} | {p[name]['right']} of {p[name]['total']} | "
                f"{p[name]['right'] / p[name]['total']:.1%} |"
                for name in ("before", "after")
            ],
            "",
            "Wrong cells after the repair: "
            + (", ".join(p["after"]["wrong"]) or "none")
            + ".",
            "",
        ]
    if after:
        lines += [
            "## The agent levels on the dev side",
            "",
            f"Ranking: {ablation_agent.counts_line(after, 'ranking')}. "
            f"Questions: {ablation_agent.counts_line(after, 'questions')}. "
            'The "before" is the dev side of the ablation, measured '
            "earlier the same day.",
            "",
            *summary_table(before, after),
            "",
            "Ranking postings whose nDCG@5 changed by more than 0.005:",
            "",
            *ranking_changes(before, after),
            "",
            "## The cases of the error analysis",
            "",
            'The cases of the cause "years of experience" on the dev side, '
            "before and "
            "after.",
            "",
            *case_table(before, after),
            "",
        ]
    lines += [
        "## What it costs",
        "",
        "- A CV that shows a skill but no years now gets no credit for a "
        "requirement that carries years: the posting of ranking-007 asks "
        "for three years on each of its skills, the CV of one candidate "
        "(grade 2) names all three skills and gives no years, and it fell "
        "from the third place to the last, below candidates of grade 1. "
        "The rule is the one the probe set asks for (no years, so unknown); "
        "whether such a CV should get partial credit is a decision for a "
        "later task, not made here.",
        "- The CV tool now gives a line about years with every CV. On the "
        "question about a degree (question-009) the pre-step agent answered "
        "no three times where the CV is silent, with no quote; before it "
        "answered unknown. The gate that wants a quote for a yes or no, and "
        "the critic, turn that reply into unknown, so the reply a person "
        "gets is unchanged, but the agent's own answer got worse.",
        "- A first version of the sentence that tells the model the count "
        "made the probe cell probe-05 (one year of three asked) worse: the "
        "model said not met instead of partial. The sentence now says that "
        "fewer years than asked is partial; the probe set was used to adjust "
        "it, so the probe numbers are optimistic. A try that also put a "
        "years rule into the text of every question made the plain agent "
        "answer yes without reading the CV and was dropped; the count is "
        "given only through the CV tool and the critic.",
        "",
        "## Limits",
        "",
        "- The cases that improved are the cases the error analysis was "
        "made from, on the same dev side: the repair was built for them, so "
        "this is not independent evidence that it helps on other CVs. The "
        "held-out side was left unread for that reason and for the rule "
        "that it is read once.",
        "- The count is for the whole CV, not for one skill: a CV of ten "
        "years that used a tool in one of them shows ten. A requirement "
        "that asks for years of one tool is therefore met too easily by a "
        "long CV; this was not measured.",
        "- A CV with no dates and no figure shows none, which the repair "
        'reads as "cannot be checked"; a CV that says "many years" in '
        "words is not counted.",
        "- Small sets: five dev question examples and the probe cells; one "
        "model; the requirements of a posting can differ from run to run, "
        "so a small change in one posting is not an effect.",
        "",
    ]
    text = "\n".join(lines)
    REPORT.write_text(text, encoding="utf-8")
    return text


def main(argv: list[str] | None = None) -> int:
    """Run a part of the measurement or write the report."""
    cli = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    cli.add_argument("command", choices=["probes", "run", "report"])
    cli.add_argument("--repeat", type=int, default=3)
    args = cli.parse_args(argv)
    if args.command == "probes":
        print(json.dumps(measure_probes(args.repeat), indent=1))
    elif args.command == "run":
        tracing.enable()
        asyncio.run(run_levels(args.repeat))
        tracing.flush()
        print(report())
    else:
        print(report())
    return 0


if __name__ == "__main__":
    sys.exit(main())
