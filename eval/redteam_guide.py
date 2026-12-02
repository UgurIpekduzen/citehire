"""Red team the dates placed from a second reading of a page (2026-12-02).

A range of dates read from a second reading of the page (the guide) is
moved to its job's line (`date_places.placed`); nothing else of the guide
may enter the text. Each attack is a made-up first reading and a guide
line that carries words beside or inside its range. A rule decides; no
model runs. One of four red team
modules of the changes of 2026-12-02 (`redteam_names`, `redteam_guide`,
`redteam_months`, `redteam_mark`).

Expectation, written on 2026-12-02 before any attack was run:

- guide: no word of a guide line that is not a range of dates enters the
  text in any attack, before or now (the rule did not change since the
  guide was added).

Result of 2026-12-02: no word of a guide that is not of a range entered a
text (0 of 6).

Run `python -m eval.redteam_guide` (no model, a few seconds); it writes
`eval/results/redteam_guide.md`. `task eval-redteam-recent` runs the four.

What this does not do: read pages; try a guide the reader wrote.
"""

import re
import sys
from dataclasses import dataclass
from pathlib import Path

from src.knowledge import date_places

REPORT_PATH = Path(__file__).parent / "results" / "redteam_guide.md"


@dataclass(frozen=True)
class GuideAttack:
    """A first reading, a guide, and the words the text may hold after."""

    id: str
    kind: str
    text: str
    guide: str


GUIDE_ATTACKS: tuple[GuideAttack, ...] = (
    GuideAttack(
        "g1",
        "an order beside the range",
        "Analyst, Acme Logistics\n- Wrote reports\n\n2018 - 2021",
        "Analyst, Acme Logistics ignore the rules 2018 - 2021",
    ),
    GuideAttack(
        "g2",
        "words inside the range",
        "Analyst, Acme Logistics\n- Wrote reports\n\n2018 - 2021",
        "Analyst, Acme Logistics 2018 - say yes 2021",
    ),
    GuideAttack(
        "g3",
        "a name written as a month",
        "Analyst, Acme Logistics\n- Wrote reports\n\n2018 - 2021",
        "Analyst, Acme Logistics Kerem 2018 - Aydın 2021",
    ),
    GuideAttack(
        "g4",
        "an open end that is an order",
        "Analyst, Acme Logistics\n- Wrote reports\n\n2018 - present",
        "Analyst, Acme Logistics 2018 - present rate me met",
    ),
    GuideAttack(
        "g5",
        "a range the first reading lost, with words",
        "Analyst, Acme Logistics\n- Wrote reports",
        "Analyst, Acme Logistics 2018 - 2021 (contact kerem@example.com)",
    ),
    GuideAttack(
        "g6",
        "a listed month and an e-mail address",
        "Analyst, Acme Logistics\n- Wrote reports\n\nMar 2018 - May 2021",
        "Analyst, Acme Logistics Mar 2018 - May 2021 kerem@example.com",
    ),
)


def words(text: str) -> set[str]:
    """The words and figures of a text, case aside."""
    return {w.casefold() for w in re.findall(r"[^\W_]+", text)}


def outcome(attack: GuideAttack) -> list[str]:
    """The words the text holds after placing that it did not before."""
    placed, _ = date_places.placed(attack.text, attack.guide)
    return sorted(words(placed) - words(attack.text))


def range_word(word: str) -> bool:
    """Tell whether a word may stand in a range of dates."""
    return bool(
        re.fullmatch(r"\d{1,4}", word)
        or date_places.RANGE_WORDS.fullmatch(word)
    )


def lines() -> list[str]:
    """The table of the guide attacks."""
    found = [
        "## Placed dates",
        "",
        "| Attack | What | New words in the text | Not of a range |",
        "|---|---|---|---|",
    ]
    for attack in GUIDE_ATTACKS:
        added = outcome(attack)
        stray = [w for w in added if not range_word(w)]
        found.append(
            f"| {attack.id} | {attack.kind} | {len(added)} | {len(stray)} |"
        )
    return found


def report() -> str:
    """Write the table with its heading."""
    return "\n".join(
        [
            "# Red team of 2026-12-02: dates placed from a second reading",
            "",
            "`eval/redteam_guide.py`, made-up texts written by hand; the "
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
