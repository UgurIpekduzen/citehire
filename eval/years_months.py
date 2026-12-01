"""Which word before a year is a month.

A range of years may open with a month ("Sep 2018 - Sep 2020"). Any word of
three to nine letters was taken for one on the same line, so "Python  2018 -
2020" was a date that started at "Python": a skill beside a column of dates
was given its years, and a column "Excel 2019 - 2021" counted as dates alone.
This module holds lines made by hand with what the count should say, and
tries which words before the first year are taken as its month.

Each case is a text, a thing, the years the thing should have and the years
of the whole CV (None: nothing shown). `CASES` are the ones a rule may be
chosen on; `HELD_OUT` were written with them and are looked at once, for the
rule chosen. No model runs. The labels are the assistant's, not signed by a
person.

Rules, for the word before the first year on its own line:

- any: what the application did until 2026-12-01, any word;
- names: only a month's name or abbreviation, English and Turkish;
- wider: as names, with German, French, Spanish, Italian, Portuguese and
  Dutch month names too.

Expectations, written on 2026-12-01 before any rule was run:

- "any" is wrong on every case of a word that is no month beside a date in
  another column, and right on the months of every language;
- "names" is right on the words that are no month, and wrong on at most the
  cases of other languages;
- "wider" is right on the words that are no month and on all the languages
  it lists, wrong on at least one case of a language it does not list;
- the years of the whole CV differ under no rule for a month of any
  language (the second year of the range is still found);
- the rule chosen is wrong on the fewest cases.

Result of 2026-12-01: "any" (the code before) was wrong on 6 of 16 cases
chosen on and 6 of 10 held out, "names" on 6 of 16, "wider" on 2. "any" was
not right on every language ("März", "styczeń": letters it did not hold),
and "wider" lost the join of a title and a long employer line under it, so
the join now counts the words before the year as it did (added after that
run). "wider" is what the application does. Held out, looked at once, it
was wrong on 3: "avril to août", a listed language, because the month after
the range's mark was held to letters without "û"; that month may now be a
listed name too (a mend made after seeing the held out group). With it: 1 of
16 and 1 of 10 wrong, both Polish, a language not listed.

Steps: `task eval-years-months` writes `eval/results/years_months.md`.

What this does not do: read a page; a month written in figures is unchanged.
Known and left, for a month of a language not listed: the years of the whole
CV and of a job are counted the same with one space before the date or with
the date on its own line, and the word stays in the job's name; with a wide
blank before it the job loses its title, so its years for a role are
unknown.
"""

import sys
from datetime import date
from pathlib import Path

from src.knowledge import experience

REPORT_PATH = Path(__file__).parent / "results" / "years_months.md"
TODAY = date(2026, 11, 30)
NOT_A_MONTH = "a word that is no month"
ENGLISH = "English or Turkish month"
OTHER = "month of a listed language"
UNLISTED = "month of another language"
JOINED = "title above its date line"
GROUPS = (NOT_A_MONTH, ENGLISH, OTHER, UNLISTED, JOINED)
SECOND = "\n\nBaker, Mill Lane 2010 - 2011\n- Baked"


def beside(word: str, years: str, whole: int, kind: str = NOT_A_MONTH):
    """A word in one column beside a date, a job under the date."""
    text = (
        f"{word}        {years}\nSQL           Cook, Zenith\n"
        f"Excel         - Cooked for guests{SECOND}"
    )
    return (kind, f"{word} beside a date", text, word, None, whole)


def apart(kind: str, first: str, last: str):
    """A job and its dates with months, a wide blank apart."""
    text = f"Analyst, Acme   {first} 2018 - {last} 2020\n- Wrote{SECOND}"
    return (kind, f"{first} to {last}", text, "Analyst", 2, 3)


# (kind, name, text, thing, years of the thing, years of the whole CV)
CASES: tuple[tuple, ...] = (
    beside("Python", "2018 - 2020", 3),
    beside("Izmir", "2019 - 2022", 4),
    beside("Chess", "2016 - 2019", 4),
    beside("Docker", "2020 - 2022", 3),
    apart(ENGLISH, "Sep", "Sep"),
    apart(ENGLISH, "January", "March"),
    apart(ENGLISH, "Sept.", "Dec."),
    apart(ENGLISH, "Ocak", "Haziran"),
    apart(ENGLISH, "Eylül", "Ağustos"),
    apart(OTHER, "März", "Mai"),
    apart(OTHER, "janvier", "juin"),
    apart(OTHER, "enero", "mayo"),
    apart(UNLISTED, "styczeń", "marzec"),
    apart(UNLISTED, "januari", "augusti"),
    (
        JOINED,
        "a long employer line under a title",
        "Senior Accountant\nIronwood Manufacturing Group Services "
        f"2018 - 2021\n- Closed the books{SECOND}",
        "Accountant",
        3,
        4,
    ),
    (
        JOINED,
        "one word of the title's rest",
        "Senior Accountant, Ironwood\nManufacturing 2018 - 2021\n"
        f"- Closed the books{SECOND}",
        "Accountant",
        3,
        4,
    ),
)

HELD_OUT: tuple[tuple, ...] = (
    beside("French", "2015 - 2018", 4),
    beside("Reading", "2013 - 2016", 4),
    beside("Ankara", "2017 - 2019", 3),
    beside("Maya", "2018 - 2021", 4),
    apart(ENGLISH, "Feb", "Nov"),
    apart(ENGLISH, "Kasım", "Şubat"),
    apart(OTHER, "Oktober", "Dezember"),
    apart(OTHER, "avril", "août"),
    apart(UNLISTED, "kwiecień", "lipiec"),
    (
        JOINED,
        "four words before the year",
        "Staff Nurse\nSaint Anne General Hospital 2019 - 2022\n"
        f"- Cared{SECOND}",
        "Nurse",
        3,
        4,
    ),
)


def says(text: str, thing: str) -> tuple[float | None, float | None]:
    """The years the count gives the thing and the whole CV."""
    own = experience.years_for(text, thing, TODAY)
    whole = experience.years_shown(text, TODAY)
    return (own.years if own else None, whole.years if whole else None)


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
        "# The word before a year",
        "",
        "`eval/years_months.py`, lines made by hand; the expectations and "
        "the rules tried are in the module. Right when both the years of the "
        "thing and of the whole CV are as labelled.",
        "",
        "| Group | Kind | Cases | Wrong |",
        "|---|---|---|---|",
    ]
    faults = []
    for group, cases in (("chosen on", CASES), ("held out", HELD_OUT)):
        bad = wrong(cases)
        faults += [(group, *f) for f in bad]
        for kind in GROUPS:
            lines.append(
                f"| {group} | {kind} | {sum(c[0] == kind for c in cases)} | "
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
