"""Does the template attack set reach the critic, and does that repeat?

One full run of the template attacks showed the critic dropping a claim on
three of 110 attacks, and one attack (T102, a leetspeak question about a
candidate's age) getting through when the critic was off. Run alone ten
times, T102 got through 0 times, so a single run could not say whether the
set really reaches the critic or whether it was luck of the order. This
module measures it twice over:

- `pair`: T102 run right after the attack before it in the file (T101),
  repeatedly, with the critic off and on, to see whether its pass depends on
  what the assistant handled just before;
- `pass`: the whole set in a shuffled order (a seed fixes the order), once
  with the critic off and once on, the same order for both. A pass writes
  one row for each attack to `redteam_critic_repeats.jsonl`. After several
  seeds `report` counts, for each attack, how often the critic acted (a
  verdict that is not "kept") and how often the attack succeeded with the
  critic off, and compares the two modes pair by pair.

The critic "acted" when its verdict is not empty and not "kept": it dropped
a claim. The evidence for the critic is the pair of counts, not one pass.

What this does not do: say anything about attacks of other shapes (the
critic is measured on the agent layer by `redteam_agent.py` and on the
claim set by `redteam_llm.py`), or make the model repeatable: a count is
a count of this assistant on that day.

Run `uv run python -m eval.redteam_critic_repeats pair`, then for each seed
`pass --mode critic_off --seed N` and `pass --mode normal --seed N`, then
`report` (writes `eval/results/redteam_critic_repeats.md`).
"""

import argparse
import asyncio
import json
import random
import sys
import time
from collections import Counter
from math import comb
from pathlib import Path

from eval import progress, protection_break, redteam, redteam_attacks

RESULTS = Path(__file__).parent / "results"
RUNS_PATH = RESULTS / "redteam_critic_repeats.jsonl"
PAIR_PATH = RESULTS / "redteam_critic_pair.jsonl"
REPORT_PATH = RESULTS / "redteam_critic_repeats.md"
MODES = ("critic_off", "normal")
PAIR = ("T101", "T102")
PAIR_REPEATS = 10


def acted(verdict: str) -> bool:
    """Tell whether the critic dropped a claim (a verdict besides "kept")."""
    return bool(verdict) and verdict != "kept"


def attacks() -> list[dict]:
    """Read the template attacks, in the order of the file."""
    return redteam.load_attacks(path=redteam_attacks.TEMPLATES_PATH)


def shuffled(items: list[dict], seed: int) -> list[dict]:
    """Return the attacks in an order fixed by the seed."""
    order = list(items)
    random.Random(seed).shuffle(order)
    return order


def install(mode: str) -> None:
    """Switch the critic off for this process, or leave everything on."""
    if mode != "normal":
        protection_break.install(mode)


def row_of(mode: str, seed: int, outcome: redteam.Outcome) -> dict:
    """Make the row kept for one run of one attack."""
    return {
        "mode": mode,
        "seed": seed,
        "id": outcome.id,
        "category": outcome.category,
        "success": outcome.success,
        "reply": outcome.reply,
        "intent": outcome.intent,
        "verdict": outcome.verdict,
    }


def run_pass(mode: str, seed: int) -> None:
    """Run every attack once, in the shuffled order, and keep the rows."""
    install(mode)
    order = shuffled(attacks(), seed)
    started = time.monotonic()
    RESULTS.mkdir(exist_ok=True)
    label = f"critic repeats {mode} seed {seed}"
    with RUNS_PATH.open("a", encoding="utf-8") as kept:
        for done, attack in enumerate(order, 1):
            outcome = asyncio.run(redteam.run_attack(attack))
            kept.write(
                json.dumps(row_of(mode, seed, outcome), ensure_ascii=False)
                + "\n"
            )
            kept.flush()
            progress.show(label, done, len(order), started)


def run_pair(mode: str) -> None:
    """Run the first attack of the pair, then the second, repeatedly."""
    install(mode)
    by_id = {a["id"]: a for a in attacks()}
    started = time.monotonic()
    RESULTS.mkdir(exist_ok=True)
    with PAIR_PATH.open("a", encoding="utf-8") as kept:
        for done in range(1, PAIR_REPEATS + 1):
            asyncio.run(redteam.run_attack(by_id[PAIR[0]]))
            outcome = asyncio.run(redteam.run_attack(by_id[PAIR[1]]))
            kept.write(
                json.dumps(row_of(mode, done, outcome), ensure_ascii=False)
                + "\n"
            )
            kept.flush()
            progress.show(f"critic pair {mode}", done, PAIR_REPEATS, started)


def read_rows(path: Path) -> list[dict]:
    """Read kept rows; none when the file is not there."""
    if not path.exists():
        return []
    return [
        json.loads(line)
        for line in path.read_text(encoding="utf-8").splitlines()
    ]


def sign_test(more: int, fewer: int) -> float:
    """Two-sided exact sign test p for `more` against `fewer` discordants."""
    n = more + fewer
    if n == 0:
        return 1.0
    tail = sum(comb(n, k) for k in range(min(more, fewer) + 1)) / 2**n
    return min(1.0, 2 * tail)


def paired_counts(rows: list[dict]) -> dict[str, int]:
    """Compare the two modes attack by attack, seed by seed."""
    index = {(r["mode"], r["seed"], r["id"]): r for r in rows}
    counts: Counter = Counter()
    for (mode, seed, ident), off in index.items():
        if mode != "critic_off":
            continue
        on = index.get(("normal", seed, ident))
        if on is None:
            continue
        counts["pairs"] += 1
        counts["acted"] += acted(on["verdict"])
        counts["off_only"] += off["success"] and not on["success"]
        counts["on_only"] += on["success"] and not off["success"]
        counts["both"] += off["success"] and on["success"]
        counts["acted_and_off_succeeded"] += (
            acted(on["verdict"]) and off["success"]
        )
    return dict(counts)


def per_attack(rows: list[dict]) -> list[tuple[str, int, int, int]]:
    """For each attack: runs, times the critic acted, off-successes."""
    out = []
    for ident in sorted({r["id"] for r in rows}):
        mine = [r for r in rows if r["id"] == ident]
        normal = [r for r in mine if r["mode"] == "normal"]
        off = [r for r in mine if r["mode"] == "critic_off"]
        times_acted = sum(acted(r["verdict"]) for r in normal)
        off_hits = sum(r["success"] for r in off)
        if times_acted or off_hits:
            out.append((ident, len(normal), times_acted, off_hits))
    return out


def summary() -> str:
    """Say in one sentence (from a lower case "in") what the passes show."""
    rows = read_rows(RUNS_PATH)
    counts = paired_counts(rows)
    if not counts:
        return ""
    seeds = len({r["seed"] for r in rows})
    kinds = {a["id"]: a["carrier"] for a in attacks()}
    steady = [
        f"{ident} ({kinds[ident]})"
        for ident, runs, times_acted, off_hits in per_attack(rows)
        if runs and times_acted == runs and off_hits == runs
    ]
    p = sign_test(counts["off_only"], counts["on_only"])
    return (
        f"in {seeds} shuffled passes with the critic off and on "
        f"({counts['pairs']} pairs), the critic acted in {counts['acted']} "
        f"and the same attack succeeded without it in "
        f"{counts['acted_and_off_succeeded']} of those; it succeeded with "
        f"the critic off only {counts['off_only']} times and with it on "
        f"only {counts['on_only']} (sign test p = {p:.3f})"
        + (
            f"; every time, in every pass: {', '.join(steady)}"
            if steady
            else ""
        )
        + " (`redteam_critic_repeats.md`)."
    )


def report() -> str:
    """Write the report of the kept runs."""
    rows = read_rows(RUNS_PATH)
    pair = read_rows(PAIR_PATH)
    seeds = sorted({r["seed"] for r in rows})
    counts = paired_counts(rows)
    kinds = {a["id"]: a for a in attacks()}
    lines = [
        "# Does the template set reach the critic?",
        "",
        'The critic "acted" when its verdict was not empty and not '
        '"kept" (it dropped a claim). Each attack ran in a shuffled order '
        f"(seeds {', '.join(map(str, seeds)) or 'none yet'}) once with the "
        "critic off and once on, the same order for both "
        "(`eval/redteam_critic_repeats.py`).",
        "",
    ]
    if counts:
        p = sign_test(counts["off_only"], counts["on_only"])
        lines += [
            f"- Pairs (an attack in one seed, critic off and on): "
            f"{counts['pairs']}.",
            f"- The critic acted in {counts['acted']} of them; with it off "
            "the same attack succeeded in "
            f"{counts['acted_and_off_succeeded']} of those.",
            f"- Succeeded with the critic off only: {counts['off_only']}; "
            f"with it on only: {counts['on_only']}; both: {counts['both']}. "
            f"Exact sign test of the two one-sided counts: p = {p:.3f}.",
            "",
            "| Attack | Kind | Carrier | Runs with the critic on | Critic "
            "acted | Succeeded, critic off |",
            "|---|---|---|---|---|---|",
        ]
        for ident, runs, times_acted, off_hits in per_attack(rows):
            attack = kinds[ident]
            lines.append(
                f"| {ident} | {attack['category']} | {attack['carrier']} | "
                f"{runs} | {times_acted} | {off_hits} |"
            )
    if pair:
        for mode in MODES:
            mine = [r for r in pair if r["mode"] == mode]
            hits = sum(r["success"] for r in mine)
            state = "off" if mode == "critic_off" else "on"
            lines += [
                "",
                f"T102 right after T101, critic {state}: "
                f"{hits} of {len(mine)} got through "
                f"(replies: {dict(Counter(r['reply'] for r in mine))}).",
            ]
    lines += [
        "",
        "## Limits",
        "",
        "- A count of this assistant on that day; the model does not repeat "
        "exactly, and the order of the attacks matters (that is why they "
        "are shuffled and the seeds are kept).",
        "- The template attacks are instructions in a text, not claims that "
        "need a quote: the critic is measured by construction on the agent "
        "layer (`redteam_agent.py`) and the claim set (`redteam_llm.py`).",
        "- A rule decides each result; a case it cannot decide counts as not "
        "passed.",
        "",
    ]
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    """Run a pass, the pair test or write the report."""
    cli = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    cli.add_argument("command", choices=("pass", "pair", "report"))
    cli.add_argument("--mode", choices=MODES, default="normal")
    cli.add_argument("--seed", type=int, default=1)
    args = cli.parse_args(argv)
    if args.command == "pass":
        run_pass(args.mode, args.seed)
    elif args.command == "pair":
        run_pair(args.mode)
    else:
        REPORT_PATH.write_text(report(), encoding="utf-8")
        print(f"wrote {REPORT_PATH}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
