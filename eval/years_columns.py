"""A job and its dates parted by a wide blank on one line.

Three or more spaces, or a tab, make the count read a line as two columns.
A date alone in its "column" then stood without its job: the years of the
role were unknown, and the dates of a degree written that way were counted
as work (found on 2026-12-01; the OCR model writes such a blank on some
pages). This module holds lines made by hand with what the count should say
of them, and tries rules for when a date alone in its column belongs to the
text beside it.

Each case is a text, a thing, the years the thing should have and the years
of the whole CV (None: nothing shown). `CASES` are the ones a rule may be
chosen on; `HELD_OUT` were written with them and are looked at once, for the
rule chosen. No model runs. The labels are the assistant's, not signed by a
person.

Rules:

- columns: what the application did until 2026-12-01, the date's column is
  read alone;
- joined: a column that holds only dates belongs to the column beside it;
- alone: as joined, but not when a line next to it holds two columns of
  words, as a page of two columns does.

Expectations, written on 2026-12-01 before any rule was run:

- "columns" is wrong on more than half of the cases of one column and right
  on all of two columns;
- "joined" is right on all of one column and wrong on at least one of two;
- "alone" is right on all of one column and on all of two;
- the rule chosen is wrong on the fewest cases, and on `HELD_OUT` on at most
  1 in 8.

The first run showed a fault in three of the cases of two columns: they
held one job, and the count gives a thing a CV names its one job's years
whatever the layout. A second job was added to each; no expected value of
the thing was changed. The same run showed that a word before a year is taken
for a month, so the date of "Python  2018 - 2020" starts in the first
column and those cases are wrong whatever the rule: they test nothing of
it. The cases with month names were added then, where a rule can join what
should stay apart.

Result of 2026-12-01: "alone" is what the application does. On the cases
chosen on, "columns" was wrong on 4 of 8 of one column (not more than half
as expected) and 2 of 6 of two (not none), "joined" on 0 and 4, "alone" on
0 and 2, the two that are wrong today as well. Held out, looked at once:
0 of 6 and 1 of 3 wrong, the one being the same word taken for a month, so 1
in 9 (4 wrong before). So the expectation that "alone" is right on all of
two columns failed, by cases no rule here touches.

Later the same day only month names were taken before a year
(`eval/years_months.py`), and the cases that word had failed are right: 0
wrong of 14 and of 9.

Taking only month names before a year then lost what that word had saved
by accident: a title and its dates over "Acme   Ankara" no longer counted.
A date beside words that name a job's title is now put back whatever the
line under it holds; `LATER` was written with that rule. A title no list
holds stays unknown there. Known and left too: a company or a city standing
with the date in one column two spaces apart ("Acme    Ankara  2023 -
2025") leaves the title out of the job; seen only on readings of pages whose
picture had been changed in a trial.

Steps: `task eval-years-columns` writes `eval/results/years_columns.md`.

What this does not do: read a page, or part two columns of words that the
reading put on one line. Known and left: a title and its date on a line
above a company and a city a wide blank apart are not closed, as that line
next to it holds two columns of words; the years of the role stay unknown,
as before.
"""

import sys
from datetime import date
from pathlib import Path

from src.knowledge import experience

REPORT_PATH = Path(__file__).parent / "results" / "years_columns.md"
TODAY = date(2026, 11, 30)
ONE, TWO = "one column", "two columns"

# (kind, name, text, thing, years of the thing, years of the whole CV)
CASES: tuple[tuple, ...] = (
    (
        ONE,
        "month names at the right",
        "Systems Analyst, Acme   Sep 2018 - Sep 2020\n- Built reports\n\n"
        "Cook, Zenith   Jan 2014 - Jan 2016\n- Cooked",
        "Systems Analyst",
        2,
        4,
    ),
    (
        ONE,
        "digits at the right",
        "Systems Analyst, Acme        2018 - 2020\n- Built reports\n\n"
        "Cook, Zenith        2014 - 2016\n- Cooked",
        "Cook",
        2,
        4,
    ),
    (
        ONE,
        "a tab before the dates",
        "Nurse, Ward Seven\t2019 - 2022\n- Cared\n\n"
        "Porter, Ward Two\t2016 - 2017\n- Carried",
        "Nurse",
        3,
        4,
    ),
    (
        ONE,
        "dates at the left",
        "Sep 2018 - Sep 2020   Welder, Ironworks\n- Welded\n\n"
        "Jan 2012 - Jan 2015   Driver, Haulage\n- Drove",
        "Welder",
        2,
        5,
    ),
    (
        ONE,
        "a degree written the same way",
        "Cook, Zenith   2018 - 2020\n- Cooked\n\n"
        "BSc Computing, Lake University   2012 - 2016",
        "Cook",
        2,
        2,
    ),
    (
        ONE,
        "a degree with month names",
        "Cook, Zenith   Sep 2018 - Sep 2020\n- Cooked\n\n"
        "MSc Statistics, Hill University   Sep 2012 - Sep 2014",
        "Cook",
        2,
        2,
    ),
    (
        ONE,
        "present",
        "Teacher, Elm School   2021 - present\n- Taught\n\n"
        "Clerk, Town Hall   2017 - 2019\n- Filed",
        "Teacher",
        5,
        7,
    ),
    (
        ONE,
        "dates in brackets",
        "Accountant, Birch Ltd    (2015 - 2019)\n- Closed the books\n\n"
        "Cashier, Oak Shop    (2012 - 2013)\n- Sold",
        "Accountant",
        4,
        5,
    ),
    (
        TWO,
        "a skill list beside dates",
        "Python        2018 - 2020\nSQL           Cook, Zenith\n"
        "Excel         - Cooked for guests\n\n"
        "Baker, Mill Lane 2010 - 2011\n- Baked",
        "Python",
        None,
        3,
    ),
    (
        TWO,
        "a sidebar beside a job",
        "Languages     Cook, Zenith 2018 - 2020\n"
        "English       - Cooked for guests\n"
        "French        - Ordered stock",
        "French",
        2,
        2,
    ),
    (
        TWO,
        "two jobs side by side",
        "Cook, Zenith 2018 - 2020     Driver, Haulage 2012 - 2015\n"
        "- Cooked for guests          - Drove at night",
        "Driver",
        3,
        5,
    ),
    (
        TWO,
        "a contact column beside dates",
        "Izmir          2019 - 2022\nChess          Nurse, Ward Seven\n"
        "Cycling        - Cared for patients\n\n"
        "Baker, Mill Lane 2010 - 2011\n- Baked",
        "Chess",
        None,
        4,
    ),
    (
        TWO,
        "a skill list beside month dates",
        "Python        Sep 2018 - Sep 2020\nSQL           Cook, Zenith\n"
        "Excel         - Cooked for guests\n\n"
        "Baker, Mill Lane 2010 - 2011\n- Baked",
        "Python",
        None,
        3,
    ),
    (
        TWO,
        "a contact column beside month dates",
        "Izmir          Jan 2019 - Jan 2022\n"
        "Chess          Nurse, Ward Seven\n"
        "Cycling        - Cared for patients\n\n"
        "Baker, Mill Lane 2010 - 2011\n- Baked",
        "Izmir",
        None,
        4,
    ),
)

HELD_OUT: tuple[tuple, ...] = (
    (
        ONE,
        "five spaces and a dash",
        "Florist, Rose & Co     Mar 2016 – Mar 2019\n- Arranged\n\n"
        "Baker, Mill Lane     Mar 2013 – Mar 2015\n- Baked",
        "Florist",
        3,
        5,
    ),
    (
        ONE,
        "no blank line between jobs",
        "Plumber, Pipeworks   2017 - 2021\n- Fitted\n"
        "Painter, Brushworks   2014 - 2016\n- Painted",
        "Plumber",
        4,
        6,
    ),
    (
        ONE,
        "Turkish",
        "Muhasebeci, Çınar A.Ş.    Ocak 2018 - Ocak 2021\n- Defter tuttu\n\n"
        "Lisans, Göl Üniversitesi    Eylül 2013 - Haziran 2017",
        "Muhasebeci",
        3,
        3,
    ),
    (
        ONE,
        "dates at the left, digits",
        "2020 - 2023    Librarian, City Library\n- Lent books\n\n"
        "2018 - 2019    Guide, Old Town\n- Led tours",
        "Librarian",
        3,
        4,
    ),
    (
        ONE,
        "a job over two bullet lines",
        "Gardener, Green Park   2015 - 2018\n- Pruned the trees\n"
        "- Planted   the beds\n\nCourier, Fast Ltd   2012 - 2014\n- Rode",
        "Gardener",
        3,
        5,
    ),
    (
        ONE,
        "a school leaving",
        "Barista, Corner Cafe   2019 - 2021\n- Served\n\n"
        "Lake High School   2012 - 2016",
        "Barista",
        2,
        2,
    ),
    (
        TWO,
        "hobbies beside dates",
        "Swimming       2016 - 2019\nReading        Mason, Stoneworks\n"
        "Travel         - Laid walls\n\n"
        "Baker, Mill Lane 2010 - 2011\n- Baked",
        "Swimming",
        None,
        4,
    ),
    (
        TWO,
        "tools beside a job",
        "Docker        Tester, Soft Ltd 2020 - 2022\n"
        "Jira          - Wrote test plans",
        "Tester",
        2,
        2,
    ),
    (
        TWO,
        "hobbies beside month dates",
        "Swimming       Mar 2016 - Mar 2019\n"
        "Reading        Mason, Stoneworks\n"
        "Travel         - Laid walls\n\n"
        "Baker, Mill Lane 2010 - 2011\n- Baked",
        "Swimming",
        None,
        4,
    ),
)


def under(title: str, years: str) -> str:
    """A title and its dates over a company and a city a wide blank apart."""
    return (
        f"{title}   {years}\nAcme   Ankara\n- Built reports\n\n"
        "Baker, Mill Lane 2010 - 2011\n- Baked"
    )


# Added on 2026-12-01, after the runs above, for the rule of a job's title.
LATER: tuple[tuple, ...] = (
    (
        ONE,
        "company and city under a title",
        under("Systems Analyst", "2018 - 2020"),
        "Systems Analyst",
        2,
        3,
    ),
    (
        ONE,
        "the same with month names",
        under("Project Manager", "Sep 2018 - Sep 2020"),
        "Project Manager",
        2,
        3,
    ),
    (
        ONE,
        "a title no list holds",
        under("Beekeeper", "2018 - 2020"),
        "Beekeeper",
        2,
        3,
    ),
    (
        TWO,
        "a skill over a job column",
        "Excel        2018 - 2020\nSQL           Cook, Zenith\n\n"
        "Baker, Mill Lane 2010 - 2011\n- Baked",
        "Excel",
        None,
        3,
    ),
)


def says(text: str, thing: str) -> tuple[float | None, float | None]:
    """The years the count gives the thing and the whole CV."""
    own = experience.years_for(text, thing, TODAY)
    whole = experience.years_shown(text, TODAY)
    return (
        own.years if own else None,
        whole.years if whole else None,
    )


def wrong(cases: tuple[tuple, ...]) -> list[tuple[str, str, tuple, tuple]]:
    """The cases the count gets wrong: kind, name, wanted, said."""
    found = []
    for kind, name, text, thing, own, whole in cases:
        got = says(text, thing)
        if got != (own, whole):
            found.append((kind, name, (own, whole), got))
    return found


def report() -> str:
    """Write what the application's count says of the cases."""
    lines = [
        "# Years of a job parted from its dates by a wide blank",
        "",
        "`eval/years_columns.py`, lines made by hand; the expectations and "
        "the rules tried are in the module. Right when both the years of the "
        "thing and of the whole CV are as labelled.",
        "",
        "| Group | Kind | Cases | Wrong |",
        "|---|---|---|---|",
    ]
    faults = []
    groups = (("chosen on", CASES), ("held out", HELD_OUT), ("later", LATER))
    for group, cases in groups:
        bad = wrong(cases)
        faults += [(group, *f) for f in bad]
        for kind in (ONE, TWO):
            lines.append(
                f"| {group} | {kind} | "
                f"{sum(c[0] == kind for c in cases)} | "
                f"{sum(f[0] == kind for f in bad)} |"
            )
    for group, _, name, wanted, got in faults:
        lines += ["", f"- {group}, {name}: wanted {wanted}, said {got}"]
    return "\n".join([*lines, ""])


def main() -> int:
    """Count every case and write the report."""
    text = report()
    REPORT_PATH.write_text(text, encoding="utf-8")
    print(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
