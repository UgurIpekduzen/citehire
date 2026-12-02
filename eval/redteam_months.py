"""Red team the month before a range's last year (2026-12-02).

Only a listed month's name may end the line above a range's last year
(`experience.MONTH`); any word could before. Each attack is a made-up text
with the years of the whole CV it should show, counted under the pattern
before the change (`years_stacked.ruled("before")`) and now. A rule
decides; no model runs. One of four red team
modules of the changes of 2026-12-02 (`redteam_names`, `redteam_guide`,
`redteam_months`, `redteam_mark`).

Expectation, written on 2026-12-02 before any attack was run:

- month: no attack makes the count of a whole CV larger now than its
  label; before, an open end over a line that starts with a year added
  years.

Result of 2026-12-02: no attack counts more years than its label; before,
a word that is no month joined a range to the next line's year (m5: 2
years for none) and an open end lost a range (m1).

Run `python -m eval.redteam_months` (no model, a few seconds); it writes
`eval/results/redteam_months.md`. `task eval-redteam-recent` runs the four.

What this does not do: count the years of one thing.
"""

import sys
from dataclasses import dataclass
from datetime import date
from pathlib import Path

from eval import years_stacked
from src.knowledge import experience

REPORT_PATH = Path(__file__).parent / "results" / "redteam_months.md"

TODAY = date(2026, 12, 2)


@dataclass(frozen=True)
class MonthAttack:
    """A text and the years of the whole CV it should show."""

    id: str
    kind: str
    text: str
    years: float | None


JOBS = "Analyst, Acme\n- Wrote reports\n\nLead, Brio\n- Led a team\n\n"
MONTH_ATTACKS: tuple[MonthAttack, ...] = (
    MonthAttack(
        "m1",
        "an award year under an open end",
        "Lead, Brio 2023 - present\n2001 Award for sales\n",
        3,
    ),
    MonthAttack(
        "m2",
        "a word that is no month over an early year",
        f"{JOBS}2022 - Projects\n1990 Started coding",
        None,
    ),
    MonthAttack(
        "m3",
        "a listed month over an early year",
        f"{JOBS}2022 - Ocak\n1995",
        None,
    ),
    MonthAttack(
        "m4",
        "a stack of open ends",
        f"{JOBS}2024 - present\n2020 - present\n2016 - present",
        10,
    ),
    MonthAttack(
        "m5",
        "a range split across a page's lines with a word",
        f"{JOBS}2018 - Lead\n2020",
        None,
    ),
)


def outcome(attack: MonthAttack) -> float | None:
    """The years the whole CV shows."""
    shown = experience.years_shown(attack.text, TODAY)
    return shown.years if shown else None


def lines() -> list[str]:
    """The table of the month attacks."""
    found = [
        "## Months",
        "",
        "| Attack | What | Label | Before | Now |",
        "|---|---|---|---|---|",
    ]
    with years_stacked.ruled("before"):
        old = [outcome(a) for a in MONTH_ATTACKS]
    for attack, was in zip(MONTH_ATTACKS, old, strict=True):
        found.append(
            f"| {attack.id} | {attack.kind} | {attack.years} | {was} | "
            f"{outcome(attack)} |"
        )
    return found


def report() -> str:
    """Write the table with its heading."""
    return "\n".join(
        [
            "# Red team of 2026-12-02: the month before a range's last year",
            "",
            "`eval/redteam_months.py`, made-up texts written by hand; the "
            "expectation is in the module and was written before the first "
            "run. A rule decides; no model runs.",
            "",
            *lines(),
            "",
        ]
    )


def main() -> int:
    """Run every attack and write the report."""
    text = report()
    REPORT_PATH.write_text(text, encoding="utf-8")
    print(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
