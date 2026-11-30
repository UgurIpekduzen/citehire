"""Dates under a line: a job's must count, a study's must not.

Found on 2026-11-30: the date pattern took any word of three to nine letters
before a year for a month, across a line break too. With "Receptionist,
Hill School" over "2015 - 2019" the dates then began on the school's line,
the job read as a study and its years were not counted. The same accident
kept a school leaving written on two lines from counting as work, so both
sides are labelled here. It shows in the count of the whole CV only: the
count for one thing reads line by line.

Every case is written by hand with the years it should give (0: nothing),
before any code was changed. No model runs.

Expectations, written on 2026-11-30 before the change:

- every job under a line with a school word counts;
- a month cut from its year onto the line above is still read with it;
- no study counts: a school leaving or a university under an education
  heading included;
- no count of the format set (typed, wrapped, read from PDF), of the golden
  set's written CVs or of the long CVs changes.

Steps: `task eval-years-dates` writes `eval/results/years_dates.md`.

What this does not do: know a place of study with no word that says so, or
tell a study from a job when no heading and no degree stands there.
"""

import sys
from datetime import date
from pathlib import Path

from src.knowledge import experience

REPORT_PATH = Path(__file__).parent / "results" / "years_dates.md"
TODAY = date(2026, 11, 30)

JOB = "job under a line"
MONTH = "month cut from its year"
STUDY = "study"
# (group, text, years it should give)
CASES: tuple[tuple[str, str, float], ...] = (
    (JOB, "Receptionist, Hill School\n2015 - 2019", 4),
    (JOB, "Cook, Oak College\n2015 - 2019", 4),
    (JOB, "Porter, City School\n2015 - present", 11),
    (JOB, "Guard, Lake University\n2015 - 2019", 4),
    (JOB, "Aşçı, Deniz Okulu\n2015 - 2019", 4),
    (JOB, "EXPERIENCE\nCaretaker, Hill High School\n2015 - 2019", 4),
    (JOB, "Barista, Acme\n2015 - 2019", 4),
    (MONTH, "Analyst, Acme Mar\n2015 - Dec 2019", 4),
    (MONTH, "Analyst, Acme, March\n2015 - March\n2019", 4),
    (MONTH, "Analist, Acme Eylül\n2015 - Ocak 2019", 4),
    (MONTH, "Analyst, Acme Sept.\n2015 - 2019", 4),
    (MONTH, "Analyst, Acme, Januar 2015 - Dezember 2019", 4),
    # Added after the first form of the change, which would have lost it.
    (MONTH, "Analyst, Acme, Januar 2015 - Dezember\n2019", 4),
    (STUDY, "EDUCATION\nHill High School\n2008 - 2012", 0),
    (STUDY, "Hill High School\n2008 - 2012", 0),
    (STUDY, "EDUCATION\nLake University\n2008 - 2012", 0),
    (STUDY, "Education\nCity College\n2008 - 2012", 0),
    (STUDY, "EĞİTİM\nDeniz Lisesi\n2008 - 2012", 0),
    (STUDY, "BSc Maths, Oak College\n2008 - 2012", 0),
    (STUDY, "Hill High School 2008 - 2012", 0),
)
# Cases as labelled before the change, counted by this module then.
BEFORE = {JOB: 5, MONTH: 0, STUDY: 2}


def years(text: str) -> float:
    """The whole count of a text, 0 when it shows none."""
    shown = experience.years_shown(text, TODAY)
    return shown.years if shown else 0.0


def wrong(cases: tuple[tuple[str, str, float], ...]) -> list[tuple]:
    """The cases that give other years, with what they gave."""
    return [
        (group, text, want, got)
        for group, text, want in cases
        if (got := years(text)) != want
    ]


def report(cases: tuple[tuple[str, str, float], ...] = CASES) -> str:
    """Counts by group, before and now, and the cases still wrong."""
    found = wrong(cases)
    lines = [
        "# Dates under a line: whose are they",
        "",
        "`eval/years_dates.py`, cases labelled by hand. No model. The "
        "expectations are in the module.",
        "",
        "| Group | Cases | Wrong before the change | Wrong now |",
        "|---|---|---|---|",
    ]
    for group in (JOB, MONTH, STUDY):
        lines.append(
            f"| {group} | {sum(c[0] == group for c in cases)} | "
            f"{BEFORE.get(group, '-')} | "
            f"{sum(f[0] == group for f in found)} |"
        )
    lines += ["", "## Wrong now", ""]
    lines += [
        f"- {group}: {text.replace(chr(10), ' / ')!r}: should give {want}, "
        f"gives {got}"
        for group, text, want, got in found
    ]
    lines += [
        "",
        "## Limits",
        "",
        "- Few cases, written by hand, by whoever wrote the rule.",
        "- A place of study with no degree and no heading over it is told "
        "from a job by its words only.",
        "",
    ]
    return "\n".join(lines)


def main() -> int:
    """Write the report."""
    text = report()
    REPORT_PATH.write_text(text, encoding="utf-8")
    print(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
