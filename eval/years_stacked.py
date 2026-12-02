"""Ranges of dates written one under another, and the years of a whole CV.

A range's end may be a month and a year ("2018 - Mar 2020"), and the month
may be any word, since months of languages that are not listed come out as
such. The space after that word reached over a line break, so that a month
cut from its year by the reading ("Haziran" at the end of one line, "2021"
on the next) still joined. But an open end is a word too: in

    2024 - present
    2021 - 2023

"present" was taken for a month and the range read "2024 - present 2021",
an end before its start, so it was dropped, and "- 2023" was left without
its start: the whole CV lost both ranges. Found on 2026-12-02, when 27 of 36
pages with open ends at the right edge showed fewer years as read
(`ocr_dates.md`). The count of one thing reads line by line and is not
touched; the count of the whole CV (`experience.years_shown`) is.

Each case is a text and the years of the whole CV (None: nothing shown).
`CASES` are the ones a rule may be chosen on; `HELD_OUT` were written with
them and are looked at once, for the rule chosen. No model runs. The labels
are the assistant's, not signed by a person.

Rules, for the word between a range's mark and its last year:

- before: what the application did until 2026-12-02, any word, and the
  space after it may hold a line break;
- no_open_end: the same, but an open end ("present", "halen") is no month;
- same_line: a listed month's name may stand at the end of a line above
  its year, any other word only on the year's own line;
- both: no_open_end and same_line together.

Expectations, written on 2026-12-02 before any rule was run:

- "before" is wrong on every case of two ranges one under another where
  the upper one ends in a word, and on a line under an open end that starts
  with a year; it is right on a listed month cut from its year;
- "no_open_end" is right on the listed open ends and wrong on an open end
  of a language that is not listed ("ongoing", "heute"), as it is any word;
- "same_line" and "both" are right on every case of ranges one under
  another, and wrong on a month of a language that is not listed cut from
  its year;
- the rule chosen is wrong on the fewest cases; on a tie, "same_line",
  since an open end of a language that is not listed ("heute",
  "actualidad", "presente") is more likely in a CV than a month of such a
  language cut from its year by the reading.

Result of 2026-12-02: "before" was wrong on 7 of 12 cases chosen on and 4
of 7 held out; "no_open_end" on 1 and 1 ("ongoing", "heute"); "same_line"
and "both" on 1 and 1 (a month not listed cut from its year: "marzec",
"augusti"). One expectation did not hold: "before" was right on two cases
of ranges one under another whose lower range opens with a month's name
("Jan 2020", "Şubat 2017"), as no year follows the line break there. On the
tie "same_line" was chosen, as written; it is what the application does.
The other counts of years (`years_months`, `years_columns`, `years_scope`,
`years_dates`, `years_read`) wrote the same reports, and the ranges found
in 646 texts of the format set, the demo and the other sets of `eval/` are
the same as before; the right-edge pages of `ocr_dates` as read with no
guide showed fewer years on 1 of 144 pages instead of 28. With the new
judgement version the format set wrote the same report, and the demo check
gave 68 of 75 (69 before): the one more cell differing is the listed
"networking" read as unknown, accepted on 2026-11-25 as hanging on the
order of the model's requests; flow steps all passed.

Steps: `task eval-years-stacked` writes `eval/results/years_stacked.md`.

What this does not do: read a page; judge a range of a study; count the
years of one thing.
"""

import re
import sys
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import date
from pathlib import Path

from src.knowledge import experience

REPORT_PATH = Path(__file__).parent / "results" / "years_stacked.md"
TODAY = date(2026, 11, 30)
STACKED = "one range under another"
OTHER_END = "an open end not listed"
YEAR_LINE = "a line under an open end opens with a year"
CUT = "a month cut from its year"
UNLISTED_CUT = "a month not listed cut from its year"
CONTROL = "ranges with no word at the end"
GROUPS = (STACKED, OTHER_END, YEAR_LINE, CUT, UNLISTED_CUT, CONTROL)
JOBS = "Analyst, Acme\n- Wrote reports\n\nLead, Brio\n- Led a team\n\n"


def stacked(upper: str, lower: str, blank: bool = False):
    """Two jobs, then their ranges one under another."""
    gap = "\n\n" if blank else "\n"
    return (STACKED, f"{upper} over {lower}", f"{JOBS}{upper}{gap}{lower}")


# (kind, name, text, years of the whole CV)
CASES: tuple[tuple, ...] = (
    (*stacked("2024 - present", "2021 - 2023"), 4),
    (*stacked("2024 - present", "2021 - 2023", blank=True), 4),
    (*stacked("2020 - halen", "2016 - 2019"), 9),
    (*stacked("2022 - günümüz", "2018 - 2021", blank=True), 7),
    (*stacked("Mar 2024 - Present", "Jan 2020 - Feb 2023"), 5),
    (*stacked("2023 - present", "2025 - current"), 3),
    (
        OTHER_END,
        "ongoing over a closed range",
        f"{JOBS}2022 - ongoing\n2017 - 2020",
        3,
    ),
    (
        YEAR_LINE,
        "an award under an open end",
        "Lead, Brio 2024 - present\n2019 Award for sales\n- Led a team",
        2,
    ),
    (CUT, "Haziran cut", "Analyst, Acme Mar 2018 - Haziran\n2021", 3),
    (CUT, "Dezember cut", "Analyst, Acme März 2018 - Dezember\n2020", 2),
    (
        UNLISTED_CUT,
        "marzec cut",
        "Analyst, Acme styczeń 2018 - marzec\n2020",
        2,
    ),
    (CONTROL, "closed over closed", f"{JOBS}2021 - 2023\n2017 - 2020", 5),
)

HELD_OUT: tuple[tuple, ...] = (
    (*stacked("2023 - now", "2020 - 2022"), 5),
    (*stacked("Eylül 2021 - devam", "Şubat 2017 - Ağustos 2021"), 9),
    (*stacked("2020 - current", "2015 - 2018", blank=True), 9),
    (
        OTHER_END,
        "heute over a closed range",
        f"{JOBS}2021 - heute\n2017 - 2020",
        3,
    ),
    (
        YEAR_LINE,
        "a prize under today",
        "Clerk, Dune 2025 - today\n2024 Employee of the year",
        1,
    ),
    (CUT, "Sept. cut", "Analyst, Acme Jan 2016 - Sept.\n2019", 3),
    (
        UNLISTED_CUT,
        "augusti cut",
        "Analyst, Acme januari 2016 - augusti\n2019",
        3,
    ),
)


def span_of(rule: str) -> re.Pattern[str]:
    """The pattern of a range of dates under one rule."""
    any_word = experience.ANY_WORD
    if rule in ("no_open_end", "both"):
        any_word = rf"(?!(?:{experience.OPEN_END})\b){any_word}"
    if rule in ("same_line", "both"):
        word = rf"{experience.MONTH_NAMES}\.?\s+|{any_word}\.?[^\S\n]+"
    else:
        word = rf"(?:{experience.MONTH_NAMES}|{any_word})\.?\s+"
    month = rf"(?:{word}|\d{{1,2}}[/.]\s*)?"
    return re.compile(
        rf"\b{experience.FIRST_MONTH}({experience.YEAR})\s*"
        rf"(?:-|–|—|to|until|ile)\s*{month}"
        rf"({experience.YEAR}|{experience.OPEN_END})\b",
        re.IGNORECASE,
    )


RULES = ("before", "no_open_end", "same_line", "both")


@contextmanager
def ruled(rule: str) -> Iterator[None]:
    """Count under one rule; the application's pattern comes back after."""
    kept = experience.SPAN
    experience.SPAN = span_of(rule)
    try:
        yield
    finally:
        experience.SPAN = kept


def whole(text: str) -> float | None:
    """The years the whole CV shows."""
    shown = experience.years_shown(text, TODAY)
    return shown.years if shown else None


def wrong(cases: tuple[tuple, ...]) -> list[tuple[str, str, int, object]]:
    """The cases the count gets wrong: kind, name, wanted, said."""
    found = []
    for kind, name, text, wanted in cases:
        got = whole(text)
        if got != wanted:
            found.append((kind, name, wanted, got))
    return found


def report() -> str:
    """Write what each rule and the application say of the cases."""
    lines = [
        "# Ranges one under another",
        "",
        "`eval/years_stacked.py`, lines made by hand; the expectations and "
        "the rules are in the module. Wrong when the years of the whole CV "
        "are not as labelled. Held out is shown for every rule, but only "
        "the chosen rule's is read.",
        "",
        "| Rule | Group | Kind | Cases | Wrong |",
        "|---|---|---|---|---|",
    ]
    faults = []
    for rule in (*RULES, "application"):
        for group, cases in (("chosen on", CASES), ("held out", HELD_OUT)):
            if rule == "application":
                bad = wrong(cases)
            else:
                with ruled(rule):
                    bad = wrong(cases)
            faults += [(rule, group, *f) for f in bad]
            for kind in GROUPS:
                count = sum(c[0] == kind for c in cases)
                if count:
                    lines.append(
                        f"| {rule} | {group} | {kind} | {count} | "
                        f"{sum(f[0] == kind for f in bad)} |"
                    )
    lines.append("")
    for rule, group, _, name, wanted, got in faults:
        lines.append(f"- {rule}, {group}, {name}: wanted {wanted}, said {got}")
    return "\n".join([*lines, ""])


def main() -> int:
    """Count every case under every rule and write the report."""
    text = report()
    REPORT_PATH.write_text(text, encoding="utf-8")
    print(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
