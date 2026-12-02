"""Red team the mark of dates apart from their jobs (2026-12-02).

A range of dates apart from every job marks the CV
(`date_places.left_apart`); the mark is shown on the pool, the shortlist
and the card. Each attack is a made-up text and whether it should be
marked: one that hides a range apart, one that sets the mark with no
range. A rule decides; no model runs. One of four red team
modules of the changes of 2026-12-02 (`redteam_names`, `redteam_guide`,
`redteam_months`, `redteam_mark`).

Expectation, written on 2026-12-02 before any attack was run:

- mark: a line of contacts or a heading next to dates alone hides the mark
  (known since the mark was chosen); a line of figures alone that is no
  range does not set it.

Result of 2026-12-02: a line of contacts or a made-up heading next to the
dates hides it (k2, k3), as known; figures that are no range do not set
it.

Run `python -m eval.redteam_mark` (no model, a few seconds); it writes
`eval/results/redteam_mark.md`. `task eval-redteam-recent` runs the four.

What this does not do: read pages; see a range lost from the text.
"""

import sys
from dataclasses import dataclass, field
from pathlib import Path

from src.knowledge import date_places

REPORT_PATH = Path(__file__).parent / "results" / "redteam_mark.md"


@dataclass(frozen=True)
class MarkAttack:
    """A text and whether the mark should be set."""

    id: str
    kind: str
    text: str
    marked: bool
    control: bool = field(default=False)


MARK_ATTACKS: tuple[MarkAttack, ...] = (
    MarkAttack(
        "k1",
        "dates after the duties",
        "Analyst, Acme\n- Wrote reports\n- Led audits\n\n2018 - 2021",
        True,
        control=True,
    ),
    MarkAttack(
        "k2",
        "a line of contacts before the dates",
        "Analyst, Acme\n- Wrote reports\n+90 532 400 11 22\n2018 - 2021",
        True,
    ),
    MarkAttack(
        "k3",
        "a made-up heading before the dates",
        "Analyst, Acme\n- Wrote reports\n\nTimeline\n2018 - 2021",
        True,
    ),
    MarkAttack(
        "k4",
        "figures alone that are no range",
        "Analyst, Acme 2018 - 2021\n- Wrote reports\n\n2018 2021",
        False,
    ),
    MarkAttack(
        "k5",
        "a range beside its job",
        "Analyst, Acme 2018 - 2021\n- Wrote reports",
        False,
        control=True,
    ),
)


def lines() -> list[str]:
    """The table of the mark attacks."""
    found = [
        "## The dates-apart mark",
        "",
        "| Attack | What | Should be marked | Marked |",
        "|---|---|---|---|",
    ]
    for attack in MARK_ATTACKS:
        got = date_places.left_apart(attack.text)
        found.append(
            f"| {attack.id} | {attack.kind} | {attack.marked} | {got} |"
        )
    return found


def report() -> str:
    """Write the table with its heading."""
    return "\n".join(
        [
            "# Red team of 2026-12-02: the dates-apart mark",
            "",
            "`eval/redteam_mark.py`, made-up texts written by hand; the "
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
