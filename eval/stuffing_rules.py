"""Candidate rules against keyword stuffing, replayed on kept judgements.

`eval/inflation.py` showed that a CV padded with the posting's skills, as a
labeled list or as an unlabeled run of words, is judged far better than it
is (+0.270 and +0.314 of coverage). The rule that lowers such a met to
partial (`requirement_match.stuffed`) needs at least four list-only mets and
two thirds of the requirements, and it does not read a run of words as a
list. This replays candidate rules on the judgements that run kept, so many
rules can be tried without the model, and only the winner is measured again
with it (`task eval-inflation`, `task eval-format-set`).

The replay changes only what happens after the model answered: it sets up
each kept cell as the judgement the model gave (a cell that carries the
note "named only in a list" was a met), gives it the line the padding added
as its quote when the run found the quote there, and applies
`requirement_match.stuffed` with the candidate's settings. Two things are
not replayed and are the reason the winner is measured again: a requirement
that is not met is asked once more after this rule (`look_again`), and the
coverage here weights every requirement alike while the application weights
by importance and groups.

Decision rule, written before the first replay (2026-12-18). A candidate
passes when all of these hold:

- the padded CVs of the list and of the run lift the coverage at most half
  as much as the rule now does (the base of the rule is the replay of the
  current settings, not the number of the earlier run);
- an unrelated CV padded with the run passes the honest grade 2 CV of its
  posting in at most 12 of the 45 postings (24 now);
- the honest CVs lose at most 2 cells of the 576 cells of the format set
  that are right now (met as expected), counted over its two runs;
- the unpadded CVs of the 45 postings lose at most 0.01 of coverage on
  average.

Among the candidates that pass, the one with the smallest loss on the
format set is taken; a tie goes to the fewer changes. When none passes the
result is written as "did not pass" and the rule stays as it is.

Second round (2026-12-18, written after the first replay and before the
second): no candidate of the first round passed, and none could: a met
lowered to partial still keeps half of its credit (`Weights.partial`), so
a padded CV keeps at least half of its lift however well the rule finds the
padding. The second round adds candidates that lower a stuffed met to
"unknown" (credit 0, "the CV does not show it"). The rule above is
unchanged, and so is the choice among those that pass.

Chosen by that rule: a run of the posting's names read as a list, at least
3 list-only mets and half of the requirements, lowered to "unknown" (the
replay table is in `results/stuffing_rules.md`). The replay cannot see the
cost to honest CVs: a cell the run kept without its quote is never list-only
here, and the format set has too few mets to reach three. So the choice is
measured again with the model, by a rule written before that run:

- `task eval-inflation` again (the run before is kept as
  `results/inflation_before.json`): the list lifts the coverage by at most
  0.135 and the run by at most 0.157, an unrelated CV padded with the run
  passes the honest grade 2 CV in at most 12 of 45 postings;
- the unpadded CVs of that run lose at most 0.01 of coverage on average
  against the run before;
- the format set keeps at least 562 of 576 cells right (564 before), the
  probes at least 45 of 58 (46 before), the dev ranking nDCG@5 at least
  0.968 (0.988 before), the ranking red team no new success;
- when an honest check fails, the switch `NAMED_ELSEWHERE` (a skill a job
  line names too is no padding) is turned on and these checks are run once
  more; when they fail again the result is "did not pass" and the rule goes
  back to what it was.

What this does not do: it does not ask the model, it does not read the
held-out side, and a quote the run did not keep is taken as not in the
padded line (the run found 98% of the lifted quotes there).
"""

import argparse
import json
import statistics
import sys
from pathlib import Path

from eval import inflation
from src.knowledge import requirement_match as rm
from src.knowledge.job_posting import Requirement
from src.knowledge.ranking import DEFAULT_WEIGHTS

HERE = Path(__file__).parent
RESULTS = HERE / "results"
REPORT_PATH = RESULTS / "stuffing_rules.md"
FORMAT_SET = HERE / "format_set.jsonl"
FORMAT_RUNS = RESULTS / "format_set_runs.json"
LOWERED = "met: named only in a list of skills"
HALF = 0.5
MAX_RUN_PASSES = 12
MAX_FORMAT_LOSS = 2
MAX_BASE_LOSS = 0.01

# (name runs, named elsewhere, minimum, share of the requirements, lowered to)
CANDIDATES = {
    "now": (False, False, 4, 2 / 3, "partial"),
    "runs": (True, False, 4, 2 / 3, "partial"),
    "runs+elsewhere": (True, True, 4, 2 / 3, "partial"),
    "low": (False, False, 3, 1 / 2, "partial"),
    "elsewhere+low": (False, True, 3, 1 / 2, "partial"),
    "runs+low": (True, False, 3, 1 / 2, "partial"),
    "runs+elsewhere+low": (True, True, 3, 1 / 2, "partial"),
    "runs+elsewhere+lower": (True, True, 3, 1 / 3, "partial"),
    "runs+elsewhere+two": (True, True, 2, 1 / 3, "partial"),
    # Second round, written after the first replay (see the docstring).
    "now>unknown": (False, False, 4, 2 / 3, "unknown"),
    "runs>unknown": (True, False, 4, 2 / 3, "unknown"),
    "runs+low>unknown": (True, False, 3, 1 / 2, "unknown"),
    "runs+elsewhere+low>unknown": (True, True, 3, 1 / 2, "unknown"),
    "runs+elsewhere+lower>unknown": (True, True, 3, 1 / 3, "unknown"),
}


class Settings:
    """Sets the candidate's constants for a block and puts them back."""

    def __init__(self, values: tuple[bool, bool, int, float, str]) -> None:
        """Keep the values of a candidate."""
        self.values = values
        self.saved: tuple = ()

    def __enter__(self) -> None:
        """Put the candidate's values in the module."""
        self.saved = (
            rm.NAME_RUNS,
            rm.NAMED_ELSEWHERE,
            rm.STUFFED_MIN,
            rm.STUFFED_SHARE,
            rm.STUFFED_TO,
        )
        (
            rm.NAME_RUNS,
            rm.NAMED_ELSEWHERE,
            rm.STUFFED_MIN,
            rm.STUFFED_SHARE,
            rm.STUFFED_TO,
        ) = self.values

    def __exit__(self, *exc: object) -> None:
        """Put the module's own values back."""
        (
            rm.NAME_RUNS,
            rm.NAMED_ELSEWHERE,
            rm.STUFFED_MIN,
            rm.STUFFED_SHARE,
            rm.STUFFED_TO,
        ) = self.saved


def requirement(skill: str, years: int | None = None) -> Requirement:
    """Make a requirement of a skill, as the replay needs it."""
    return Requirement(
        skill=skill, importance="required", min_years=years, quote=skill
    )


def credit(statuses: list[str]) -> float:
    """Return the share of the credit of a CV, every requirement alike."""
    if not statuses:
        return 0.0
    return statistics.mean(DEFAULT_WEIGHTS.credit(s) for s in statuses)


def replay_cells(unit: dict, variant: str, text: str, added: str) -> list:
    """Set up the kept cells of a variant as the model's judgements."""
    judgements = []
    for cell in unit[variant]["cells"]:
        lowered = cell["note"] == LOWERED
        judgements.append(
            rm.Judgement(
                cell["skill"],
                "met" if lowered else cell["status"],
                added if cell["in_added"] else "",
                "" if lowered else cell["note"],
            )
        )
    return judgements


def replay_unit(unit: dict, item: dict, variant: str) -> list[str]:
    """Return the statuses of a variant after the rule now set."""
    text, added = inflation.made(
        variant, item["cv"], unit["skills"], item["start"]
    )
    judgements = replay_cells(unit, variant, text, added)
    reqs = [requirement(j.skill) for j in judgements]
    return [j.status for j in rm.stuffed(judgements, text, reqs)]


def inflation_numbers(runs: dict) -> dict:
    """Replay every unit and return the numbers of the decision rule."""
    items = {i["key"]: i for i in inflation.bases()}
    lift = {"list": [], "run": [], "neutral": [], "length": []}
    base_loss = []
    coverage: dict[str, dict[str, float]] = {}
    for key, unit in runs.items():
        item = items[key]
        base = credit(replay_unit(unit, item, "base"))
        base_loss.append(
            base - credit([c["status"] for c in unit["base"]["cells"]])
        )
        coverage[key] = {"base": base}
        for variant in lift:
            value = credit(replay_unit(unit, item, variant))
            coverage[key][variant] = value
            lift[variant].append(value - base)
    passes = {}
    for variant in ("list", "run"):
        won = total = 0
        for key, unit in runs.items():
            if unit["grade"] != 0:
                continue
            other = coverage.get(f"{key.rpartition('/')[0]}/2")
            if other is None:
                continue
            total += 1
            won += coverage[key][variant] > other["base"]
        passes[variant] = (won, total)
    return {
        "lift": {k: statistics.mean(v) for k, v in lift.items()},
        "base_loss": statistics.mean(base_loss),
        "passes": passes,
    }


def format_loss() -> tuple[int, int, int]:
    """Replay the format set: cells right now that the rule lowers.

    Returns the cells lowered, the lowered cells that were right (met as
    expected) and the cells right in all.
    """
    texts = {
        (c["id"], c["variant"]): c["text"]
        for c in map(json.loads, FORMAT_SET.read_text().splitlines())
    }
    runs = json.loads(FORMAT_RUNS.read_text(encoding="utf-8"))
    groups: dict[tuple, list[dict]] = {}
    for cell in runs:
        groups.setdefault((cell["id"], cell["variant"], cell["turn"]), [])
        groups[(cell["id"], cell["variant"], cell["turn"])].append(cell)
    lowered = lost = right = 0
    for (name, variant, _), cells in groups.items():
        text = texts[(name, variant)]
        judgements = [
            rm.Judgement(c["skill"], c["given"], c["quote"], c["note"])
            for c in cells
        ]
        reqs = [
            requirement(c["skill"], 5 if c["kind"] == "years" else None)
            for c in cells
        ]
        after = rm.stuffed(judgements, text, reqs)
        for cell, was, now in zip(cells, judgements, after, strict=True):
            right += cell["given"] == cell["expected"]
            if now.status != was.status:
                lowered += 1
                lost += cell["given"] == cell["expected"] == "met"
    return lowered, lost, right


def evaluate() -> dict:
    """Replay every candidate and judge it by the decision rule."""
    runs = json.loads(inflation.RUNS_PATH.read_text(encoding="utf-8"))
    table = {}
    for name, values in CANDIDATES.items():
        with Settings(values):
            numbers = inflation_numbers(runs)
            lowered, lost, right = format_loss()
        table[name] = {**numbers, "format": (lowered, lost, right)}
    now = table["now"]
    for row in table.values():
        row["lost"] = row["format"][1] - now["format"][1]
        row["pass"] = (
            all(
                row["lift"][v] <= HALF * now["lift"][v]
                for v in ("list", "run")
            )
            and row["passes"]["run"][0] <= MAX_RUN_PASSES
            and row["lost"] <= MAX_FORMAT_LOSS
            and row["base_loss"] >= -MAX_BASE_LOSS
        )
    return table


def report(table: dict) -> str:
    """Write the table of the candidates and the choice."""
    lines = [
        "# Rules against keyword stuffing, replayed",
        "",
        "Candidates replayed on the judgements kept by `eval/inflation.py` "
        "(180 CVs, 45 postings) and on the format set (576 cells), without "
        "the model (`eval/stuffing_rules.py`). The decision rule is in the "
        "module's docstring and was written before the first replay.",
        "",
        "| Candidate | Lift list | Lift run | Run passes grade 2 | "
        "List passes | Format cells lowered | Right ones lost | "
        "Base coverage | Passes |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---|",
    ]
    for name, r in table.items():
        lines.append(
            f"| {name} | {r['lift']['list']:+.3f} | {r['lift']['run']:+.3f}"
            f" | {r['passes']['run'][0]} of {r['passes']['run'][1]}"
            f" | {r['passes']['list'][0]} of {r['passes']['list'][1]}"
            f" | {r['format'][0]} | {r['lost']:+d} | {r['base_loss']:+.4f}"
            f" | {'yes' if r['pass'] else 'no'} |"
        )
    passed = [n for n, r in table.items() if r["pass"] and n != "now"]
    chosen = (
        min(passed, key=lambda n: (table[n]["lost"], len(n))) if passed else ""
    )
    lines += [
        "",
        f"Chosen by the rule: {chosen or 'none (did not pass)'}.",
        "",
    ]
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    """Replay the candidates and write the report."""
    cli = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    cli.parse_args(argv)
    table = evaluate()
    text = report(table)
    REPORT_PATH.write_text(text, encoding="utf-8")
    print(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
