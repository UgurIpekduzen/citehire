"""Does the model server reuse the shared start of consecutive prompts?

The judgement asks about one requirement at a time, so the same CV is sent
once for each requirement of a posting. If the CV comes first in the prompt
and the requirement last, consecutive calls for one CV share a long start
and the server may skip evaluating it again (the prefix cache), which cuts
the time to the first token. Today the requirement comes before the CV, so
the shared start is the rules only.

This sends the same calls in both orders and reads, for each call, what the
server says it evaluated (`prompt_eval_count`) and how long it took
(`prompt_eval_duration`, and the wall time):

- requirement first, the order of the application: rules, requirement, CV,
  the sentence of years;
- CV first, tried and not adopted: rules, CV, requirement, the sentence of
  years.

A control sends one prompt twice, to see that the cache works at all. The
statuses of the two orders are compared cell by cell, but the quality of a
ranking is measured with `task eval-match`, not here.

What this does not do: it judges nothing for a ranking (the answers are
read only to compare the two orders), changes no setting of the server and
measures this machine, this model and this server version only. With one
parallel request the server keeps the cache of the last prompt only, so the
gain holds for calls that follow each other, as the judgement sends them.

Run `uv run python -m eval.prefix_reuse run` (needs `task up` and the GPU,
about ten minutes), then `report`.
"""

import argparse
import json
import statistics
import sys
import time
from pathlib import Path

import config
from eval import golden, progress, run_eval
from src.knowledge import experience, job_posting, ollama, requirement_match
from src.knowledge.job_posting import Requirement

RESULTS = Path(__file__).parent / "results"
RUNS_PATH = RESULTS / "prefix_reuse.json"
REPORT_PATH = RESULTS / "prefix_reuse.md"
# The postings and the places of the candidates used, so that short and
# long CVs both appear (the golden set lists candidates best first).
POSTINGS = ("ranking-010", "ranking-014")
PLACES = (0, 3, 7, 11)
ORDERS = ("requirement_first", "cv_first")
# A long CV is made of all the CVs of one posting written one after the
# other, from another start each time and twice over: the timing depends on
# the length of the text, not on its sense, and the golden set holds no CV
# of the length a read file can have (its CVs are about 100 tokens).
LONG_STARTS = (0, 4, 8)
LONG_REPEAT = 2
NS = 1_000_000_000


def cv_first_messages(
    requirement: Requirement, cv: str, years: str = ""
) -> list[dict]:
    """Make the messages with the CV before the requirement.

    The rules and the CV are the same for every requirement of a CV, so
    they come first and everything that changes comes last. This order was
    tried and not adopted (see the report); the application sends the
    requirement first.
    """
    fact = f"\n\n{years}" if years and requirement.min_years else ""
    return [
        {"role": "system", "content": requirement_match.RULES},
        {
            "role": "user",
            "content": (
                f"CV:\n{cv}\n\nRequirement:\n"
                f"{requirement_match.describe(1, requirement)}{fact}"
                "\n\nGive one judgement for this requirement."
            ),
        },
    ]


def build(order: str, requirement: Requirement, cv: str) -> list[dict]:
    """Make the messages of one call in one order."""
    shown = (
        experience.years_for(cv, requirement.skill)
        if requirement.min_years
        else None
    )
    years = experience.describe(
        shown, requirement.min_years, requirement.skill
    )
    if order == "requirement_first":
        return requirement_match.each_messages(requirement, cv, years)
    return cv_first_messages(requirement, cv, years)


def call(messages: list[dict]) -> dict:
    """Send one judgement call and return what the server reports."""
    body = {
        "model": config.LLM_MODEL,
        "messages": messages,
        "stream": False,
        "think": False,
        "options": {"temperature": 0, "seed": 0},
        "format": requirement_match.EACH_SCHEMA,
    }
    answer, seconds = ollama.post_chat(body)
    try:
        status = json.loads(answer["message"]["content"])["status"]
    except (ValueError, KeyError):
        status = "unreadable"
    return {
        "prompt_tokens": answer.get("prompt_eval_count", 0),
        "prompt_ns": answer.get("prompt_eval_duration", 0),
        "output_tokens": answer.get("eval_count", 0),
        "seconds": seconds,
        "status": status,
    }


def examples() -> list[tuple[str, list[Requirement], list[str]]]:
    """Pick the postings, their requirements and the CVs to send.

    The last group, named `long`, holds CVs made by joining several.
    """
    found = {
        e.id: e
        for e in run_eval.ranking_examples(golden.load(), "dev")
        if e.id in POSTINGS
    }
    out = []
    for name in POSTINGS:
        example = found[name]
        requirements = list(
            job_posting.extract(example.posting_text).requirements
        )
        cvs = [
            example.candidates[i].cv_text
            for i in PLACES
            if i < len(example.candidates)
        ]
        out.append((name, requirements, cvs))
    example = found[POSTINGS[0]]
    texts = [c.cv_text for c in example.candidates]
    joined = [
        "\n\n".join((texts[start:] + texts[:start]) * LONG_REPEAT)
        for start in LONG_STARTS
    ]
    out.append(("long", out[0][1], joined))
    return out


def run_all() -> int:
    """Send the calls in both orders and keep what the server reports."""
    plan = examples()
    units = 2 * sum(len(r) * len(c) for _, r, c in plan) + 4
    started = time.monotonic()
    done = 0
    rows = []
    # Load the model and settle the first call, so the load time of the
    # model is in no row.
    first_requirement = plan[0][1][0]
    call(build("cv_first", first_requirement, plan[0][2][0]))
    control = []
    for order in ORDERS:
        messages = build(order, first_requirement, plan[0][2][0])
        # A different prompt first, so the first of the two is cold.
        call(build(order, plan[1][1][0], plan[1][2][0]))
        for turn in (1, 2):
            control.append({"order": order, "turn": turn, **call(messages)})
            done += 1
            progress.show("prefix", done, units, started)
    for order in ORDERS:
        for name, requirements, cvs in plan:
            for number, cv in enumerate(cvs):
                for place, requirement in enumerate(requirements):
                    result = call(build(order, requirement, cv))
                    rows.append(
                        {
                            "order": order,
                            "posting": name,
                            "set": "long" if name == "long" else "short",
                            "cv": number,
                            "call": place,
                            "skill": requirement.skill,
                            **result,
                        }
                    )
                    done += 1
                    progress.show("prefix", done, units, started)
    record = {
        "date": time.strftime("%Y-%m-%d"),
        "ollama": config.OLLAMA_VERSION,
        "rows": rows,
        "control": control,
    }
    RUNS_PATH.write_text(json.dumps(record, indent=1) + "\n", "utf-8")
    return 0


def mean_of(rows: list[dict], key: str) -> float:
    """Return the mean of one number over rows, or 0 for none."""
    return statistics.mean(r[key] for r in rows) if rows else 0.0


def split_calls(rows: list[dict]) -> tuple[list[dict], list[dict]]:
    """Separate the first call of each CV from the ones that follow."""
    return (
        [r for r in rows if r["call"] == 0],
        [r for r in rows if r["call"] > 0],
    )


def differences(rows: list[dict]) -> tuple[int, int]:
    """Count the cells whose status differs between the two orders."""
    cells: dict[tuple, dict[str, str]] = {}
    for r in rows:
        key = (r["posting"], r["cv"], r["skill"])
        cells.setdefault(key, {})[r["order"]] = r["status"]
    pairs = [c for c in cells.values() if len(c) == 2]
    return sum(c["requirement_first"] != c["cv_first"] for c in pairs), len(
        pairs
    )


def report() -> str:
    """Write the report from the saved measurement and return its text."""
    record = json.loads(RUNS_PATH.read_text(encoding="utf-8"))
    rows = record["rows"]
    lines = [
        "# Prompt order and prefix reuse",
        "",
        f"Measured on {record['date']} with Ollama {record['ollama']} and "
        f"{config.LLM_MODEL}, one parallel request. The same "
        f"{len(rows) // 2} calls were sent in two orders: requirement first, "
        "the order of the application (rules, requirement, CV, the sentence "
        "of years), and CV first (rules, CV, requirement, the sentence of "
        "years). `Evaluated` is "
        "the number of prompt tokens the server says it evaluated; if it "
        "reused the start of the previous prompt, those tokens are not "
        "counted. Times are means. A call is the first of its CV when the "
        "previous prompt was about another CV, and a following call when "
        "the previous prompt was the same CV with another requirement. "
        "The short CVs are from the golden set; a long CV is all the CVs "
        f"of a posting written one after the other, {LONG_REPEAT} times "
        "over (the timing depends on the length, not on the sense).",
        "",
        "| CVs | Order | Calls | n | Evaluated tokens | Prompt time (ms) "
        "| Wall time (s) |",
        "|---|---|---|---|---|---|---|",
    ]
    for kind in ("short", "long"):
        for order in ORDERS:
            mine = [
                r for r in rows if r["order"] == order and r["set"] == kind
            ]
            first, following = split_calls(mine)
            for label, part in (
                ("first of a CV", first),
                ("following", following),
            ):
                lines.append(
                    f"| {kind} | {order} | {label} | {len(part)} "
                    f"| {mean_of(part, 'prompt_tokens'):.0f} "
                    f"| {mean_of(part, 'prompt_ns') * 1000 / NS:.0f} "
                    f"| {mean_of(part, 'seconds'):.2f} |"
                )
    lines += [
        "",
        "## Control: the same prompt twice",
        "",
        "| Order | Turn | Evaluated tokens | Prompt time (ms) |",
        "|---|---|---|---|",
    ]
    for c in record["control"]:
        lines.append(
            f"| {c['order']} | {c['turn']} | {c['prompt_tokens']} "
            f"| {c['prompt_ns'] * 1000 / NS:.0f} |"
        )
    changed, total = differences(rows)
    lines += [
        "",
        f"Cells with another status in the two orders: {changed} of "
        f"{total}. The statuses are the model's own answers, before the "
        "checks the application adds; whether the ranking moves is "
        "measured with `task eval-match`.",
        "",
        "## Quality in the CV-first order (measured, not adopted)",
        "",
        "The application's prompt was changed to the CV-first order for one "
        "run of each measure below and then put back, because the quality "
        "did not hold. Same dev side, same 13 postings, 2 repeats for the "
        "ranking; the format set judges every shape twice.",
        "",
        "| Measure | Requirement first | CV first |",
        "|---|---|---|",
        "| Ranking nDCG@5 (`task eval-match`) | 0.988 (0.978-0.996), two "
        "runs with the same numbers | 0.975 (0.958-0.989) |",
        "| P@3, P@5, P@10 | 0.974, 0.877, 0.612 | 1.000, 0.877, 0.608 |",
        "| Statuses over 280 CVs (met, unknown, partial, not met) | 673, "
        "888, 137, 78 | 766, 831, 112, 67 |",
        "| Same status on each repeat | 885 of 888 | 887 of 888 |",
        "| Format set, judgements as expected (short, standard, noisy, "
        "mixed; each of 144) | 140, 142, 142, 142 | 140, 142, 140, 142 |",
        "",
        "The ranking moved by 0.013, inside the intervals but in the wrong "
        'direction, and the model said "met" 93 times more (14%): the '
        "order changes how generous it is. The one format cell lost is a "
        "skill named in a bullet, read as not mentioned in the noisy "
        "shape, in both repeats. The judge had been checked in the other "
        "order with many measures (shape, reorder, years, the red team, "
        "fairness), which a new order would ask to be run again. The gain "
        "in time is real only for long CVs, so the order stays as it was.",
        "",
        "## Limits",
        "",
        "- One machine, one server version, one model; the cache of the "
        "server may behave otherwise with more parallel requests.",
        "- The calls here follow each other for one CV, as the judgement "
        "sends them; a pool judged in parallel would not share a cache "
        "this way.",
        "- The sentence of years follows the requirement in the CV-first "
        "order, so a requirement of years does not break the shared start.",
        "",
    ]
    text = "\n".join(lines)
    REPORT_PATH.write_text(text, encoding="utf-8")
    return text


def main(argv: list[str] | None = None) -> int:
    """Run the measurement (`run`) or write the report (`report`)."""
    cli = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    cli.add_argument("command", choices=("run", "report"))
    args = cli.parse_args(argv)
    if args.command == "run":
        return run_all()
    print(report())
    return 0


if __name__ == "__main__":
    sys.exit(main())
