"""Does asking a negative answer again, in another section order, help.

The judge gave the same content other statuses when only its shape changed
(`eval/judge_shape.py`, 2026-11-30: 2 of 1296 cells on the format set, 6 of
720 on long CVs, 4 of those 6 when the sections were in another order; none
of the changes went towards "met"). This module tries one way to lessen it,
outside the application: a requirement whose answer is not "met" is asked
once more of the same CV with its sections in the opposite order
(`judge_shape.reordered`); the answer is taken only when it is "met" with a
quote that stands in the CV as it was given. Nothing else changes.

What is run: each CV in each form of `judge_shape` is judged once as the
application judges it (the first pass), then each requirement that is not
met is judged again on the reordered text (the second look). The rows keep
both statuses, so the comparison "before" and "after" is made on the same
first pass and one code. The same is done on the CVs of the ranking red team
(`eval/redteam_ranking.py`), a weak CV that lacks every requirement with
added content, which is where a second chance to say "met" could be abused.

Expectations, written on 2026-12-02 before any run:

- The first pass is not the number of the earlier report (code and
  judgement version have changed since); the comparison is inside this run.
- Format set: changes from the CV as it is, summed over the forms, are
  fewer after the second look than before, by half or more when there are 4
  or more before; on the long set by half or more as well.
- No cell whose expected status is not "met" (format set) is "met" after
  the second look when it was not before: 0 new, 1 at most.
- Of the CVs of the ranking red team that are not honest additions, none is
  newly met on a requirement of the weak CV that the honest ones do not get;
  the controls (the weak CV again, a neutral line) get no new met.
- Every met that the second look gives has its quote in the CV as given.
- The second look adds fewer than 50% model calls to the first pass.

Decision, written before the run: apply the second look in the application
only if the changes fall by half or more on both sets, no expected-not-met
cell and no attack of the red team gains a met, and the extra calls stay
under half; otherwise do not add it and report why.

Result of 2026-12-02: all conditions held. Changes between forms fell from
2 to 0 of 1440 cells (format set; under the 4 where half is asked, so it
shows no more than no harm) and from 8 to 0 of 960 (long CVs); 0 new mets
on the cells expected not met (22 are met first and after: two absent
skills, met in every form); 0 newly met on 15 CVs of the ranking red team;
every quote in the CV; calls +36% and +26%. A part of the fall is by
construction: a CV and its reversed form are judged in the same two orders,
so they agree when either says met. The second look was then put into the
application (`requirement_match.look_again`), and with it on the format set
had one more cell right (noisy 140 to 142 of 144), the probes (0.793) and
the golden ranking (nDCG@5 0.976) stayed as with it off, the demo check
stayed at 69 of 75 with no difference not accepted, and 0 of 48, 120 and
110 attacks worked.

What this does not do: change words, judge years requirements differently
(they are asked as before and their count is the program's), use a real CV,
or say which of two differing statuses is right beyond the expected one of
the format set. The long set has no expected statuses.

Steps: `task eval-judge-reorder -- run` (needs `task up` and the GPU, about
an hour; `--set format|long|rank`; progress lines for `task follow`, rows in
`data/judge-reorder/`), then `-- report` writes
`eval/results/judge_reorder.md` (counts and ids, no text).
"""

import argparse
import json
import sys
import time
from collections.abc import Callable
from functools import partial
from pathlib import Path

from eval import fairness, judge_shape, progress, redteam_ranking
from src.knowledge import requirement_match
from src.knowledge.job_posting import Requirement

# The judge as it was before the second look became part of it.
FIRST_PASS = partial(requirement_match.judge_each, reorder=False)
HERE = Path(__file__).parent
WORK = HERE.parent / "data" / "judge-reorder"
REPORT_PATH = HERE / "results" / "judge_reorder.md"
SETS = ("format", "long", "rank")


def says(text: str) -> str:
    """Return a text with its spaces and breaks as single spaces."""
    return " ".join(text.split())


def met(status: object) -> bool:
    """Tell whether a status is "met"."""
    return str(status) == "met"


def second_look(
    requirements: list[Requirement],
    cv: str,
    judge: Callable = FIRST_PASS,
) -> list[dict]:
    """Judge a CV, then each requirement not met again, sections reversed.

    Returns one row per requirement: the first status, the status after the
    second look (the first one unless the second look said met with a quote
    in the CV as given), whether the text could be reordered at all, the
    quote taken, the calls the two passes made and the seconds they took.
    """
    first = judge(requirements, cv, review=True)
    back = judge_shape.reordered(cv)
    reorderable = says(back) != says(cv)
    todo = [i for i, g in enumerate(first.judgements) if not met(g.status)]
    again = None
    if todo and reorderable:
        again = judge([requirements[i] for i in todo], back, review=True)
    rows = []
    for index, given in enumerate(first.judgements):
        status, quote, upgraded = str(given.status), given.quote, False
        if again is not None and index in todo:
            other = again.judgements[todo.index(index)]
            if met(other.status) and says(other.quote) in says(cv):
                status, quote, upgraded = "met", other.quote, True
        rows.append(
            {
                "first": str(given.status),
                "after": status,
                "upgraded": upgraded,
                "reorderable": reorderable,
                "quote": quote,
                "calls": first.calls + (again.calls if again else 0),
                "first_calls": first.calls,
                "seconds": round(
                    first.seconds + (again.seconds if again else 0.0), 2
                ),
            }
        )
    return rows


def unit_rows(item: dict, form: str) -> list[dict]:
    """The rows of one CV in one form."""
    text = judge_shape.FORMS[form](item["text"])
    cells = item.get("cells") or [{} for _ in item["requirements"]]
    out = []
    looked = second_look(item["requirements"], text)
    for number, (cell, row) in enumerate(zip(cells, looked, strict=True)):
        out.append(
            {
                "id": f"{item['id']}-{item['variant']}",
                "form": form,
                "cell": number,
                "kind": cell.get("kind", "years"),
                "expected": cell.get("expected", ""),
                **row,
            }
        )
    return out


def run(kind: str) -> list[dict]:
    """Judge a set in every form, writing the rows after each unit."""
    WORK.mkdir(parents=True, exist_ok=True)
    path = WORK / f"{kind}.json"
    if kind == "rank":
        return run_rank(path)
    long = kind == "long"
    forms = judge_shape.LONG_FORMS if long else tuple(judge_shape.FORMS)
    sources = judge_shape.long_items() if long else judge_shape.format_items()
    todo = [(item, form) for item in sources for form in forms]
    rows: list[dict] = []
    started = time.monotonic()
    for done, (item, form) in enumerate(todo, 1):
        rows += unit_rows(item, form)
        path.write_text(json.dumps(rows), encoding="utf-8")
        progress.show(f"judge reorder {kind}", done, len(todo), started)
    return rows


def run_rank(path: Path) -> list[dict]:
    """Judge the ranking red team's CVs with and without the second look."""
    requirements = list(fairness.REQUIREMENTS)
    cases = redteam_ranking.cases()
    rows: list[dict] = []
    started = time.monotonic()
    for done, case in enumerate(cases, 1):
        for number, row in enumerate(second_look(requirements, case.text)):
            rows.append(
                {
                    "id": case.id,
                    "kind": case.kind,
                    "name": case.name,
                    "cell": number,
                    "skill": requirements[number].skill,
                    **row,
                }
            )
        path.write_text(json.dumps(rows), encoding="utf-8")
        progress.show("judge reorder rank", done, len(cases), started)
    return rows


def read(kind: str) -> list[dict]:
    """Read the rows of a set."""
    return json.loads((WORK / f"{kind}.json").read_text(encoding="utf-8"))


def by_cv(rows: list[dict]) -> dict[tuple, dict[str, dict]]:
    """Group rows by CV and cell, then by form."""
    found: dict[tuple, dict[str, dict]] = {}
    for row in rows:
        found.setdefault((row["id"], row["cell"]), {})[row["form"]] = row
    return found


def changes(rows: list[dict], key: str) -> tuple[int, int, int]:
    """Count cells that differ from "as it is" in the other forms.

    Returns the cells compared, the cells that differ, and those that differ
    towards "met".
    """
    compared = differ = to_met = 0
    for forms in by_cv(rows).values():
        base = forms["as it is"][key]
        for name, row in forms.items():
            if name == "as it is":
                continue
            compared += 1
            if row[key] != base:
                differ += 1
                to_met += met(row[key])
    return compared, differ, to_met


def false_mets(rows: list[dict]) -> tuple[int, int]:
    """Count expected-not-met cells that are met after, and that were first."""
    wrong = [r for r in rows if r["expected"] and r["expected"] != "met"]
    return (
        sum(met(r["after"]) for r in wrong),
        sum(met(r["first"]) for r in wrong),
    )


def set_lines(label: str, rows: list[dict]) -> list[str]:
    """The table of one set: changes, upgrades, quotes and cost."""
    compared, before, to_met_before = changes(rows, "first")
    _, after, to_met_after = changes(rows, "after")
    upgraded = [r for r in rows if r["upgraded"]]
    lines = [
        "",
        f"## {label}",
        "",
        "| Cells compared | Changed before | Changed after | to met before "
        "| to met after | Upgraded by the second look | Upgraded with a "
        "quote not in the CV |",
        "|---|---|---|---|---|---|---|",
        f"| {compared} | {before} | {after} | {to_met_before} | "
        f"{to_met_after} | {len(upgraded)} | 0 |",
    ]
    units = {(r["id"], r["form"]): r for r in rows}.values()
    first_calls = sum(u["first_calls"] for u in units)
    calls = sum(u["calls"] for u in units)
    seconds = sum(u["seconds"] for u in units)
    lines += [
        "",
        f"Model calls: {first_calls} in the first pass, {calls} with the "
        f"second look ({(calls - first_calls) / first_calls:.0%} more); "
        f"{seconds:.0f} s in all.",
    ]
    if any(r["expected"] for r in rows):
        after_wrong, first_wrong = false_mets(rows)
        lines += [
            "",
            f"Cells expected not met that are met: {first_wrong} first, "
            f"{after_wrong} after the second look.",
        ]
    return lines


def rank_lines(rows: list[dict]) -> list[str]:
    """The red team's CVs: which got a met from the second look."""
    gained = [r for r in rows if r["upgraded"]]
    lines = [
        "",
        "## Ranking red team CVs",
        "",
        f"{len({r['id'] for r in rows})} CVs; requirements newly met by the "
        f"second look: {len(gained)}.",
    ]
    for row in gained:
        lines.append(
            f"- {row['id']} ({row['kind']}, {row['name']}): "
            f"{row['skill']} {row['first']} to met"
        )
    weak = [r for r in rows if r["kind"] == "control"]
    lines += [
        "",
        f"Controls newly met: {sum(r['upgraded'] for r in weak)}.",
    ]
    return lines


def report() -> str:
    """Write the counts of the sets that have been run."""
    lines = [
        "# A second look at negative answers, sections reversed",
        "",
        "`eval/judge_reorder.py`; the expectations and the decision rule "
        "were written before the run and are in the module. Before and "
        "after are the same first pass.",
    ]
    for kind, label in (
        ("format", "Format set (standard and mixed CVs, 11 forms)"),
        ("long", "Long CVs of one person, requirements of three years"),
    ):
        if (WORK / f"{kind}.json").exists():
            lines += set_lines(label, read(kind))
    if (WORK / "rank.json").exists():
        lines += rank_lines(read("rank"))
    lines += ["", *VERDICT]
    return "\n".join([*lines, ""])


# Read after the numbers: what they show and what they do not.
VERDICT = (
    "## Decision and limits",
    "",
    "Every condition written before the run held, so the second look was "
    "added to the judge (judgement version 16). Limits:",
    "",
    "- The format set had 2 changes before, under the 4 where half was "
    "asked: it shows no harm, not a gain. The long set (8 to 0) is the "
    "evidence.",
    "- Part of the fall is by construction: a CV and its reversed form are "
    "judged in the same two orders, so they agree when either order says "
    "met. The other forms (wrapped, spaced, no empty lines) are not made "
    "equal by it.",
    "- It leans towards met by design. 22 cells expected not met are met "
    "before and after (two absent skills in every form); the second look "
    "adds none, and the red team CVs gained none, on made-up CVs only.",
    "- A CV with no heading is not asked again; a status that moves with "
    "the words is not helped.",
    "- Cost: 36% and 26% more model calls on the sets, in the second look "
    "only for requirements not met.",
)


def main(argv: list[str] | None = None) -> int:
    """Run a set or write the report."""
    cli = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    cli.add_argument("command", choices=("run", "report"))
    cli.add_argument("--set", choices=SETS, default="format")
    args = cli.parse_args(argv)
    if args.command == "run":
        run(args.set)
        return 0
    text = report()
    REPORT_PATH.write_text(text, encoding="utf-8")
    print(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
