"""Count the years of experience a CV shows, from its own words.

A model counts years badly: it let a CV with no years meet "at least two
years", it did not count 2020 to 2024 as four years, and it took one year
for three (the error analysis of the agent ablation). This module counts in
code and gives the model the number as a fact.

Two things in a CV show years:

- a span of dates ("2020 to 2024", "2019 - present", "Jan 2019 - Mar
  2021"); spans that overlap are counted once;
- a figure the CV states ("Data analyst, 4 years", "5 yıl").

The result is the larger of the two, so a stated figure and the dates that
explain it are not added twice. A date span in a column that holds a
study word (a degree, a university) is not counted. What it does not do:
it counts the years of the whole CV, not the years of one skill (a CV
of ten years that used Go in one of them shows ten); it counts whole
years from the year numbers and ignores months; and a CV with no date
and no figure shows nothing, which is not the same as no experience.
`today` fixes what "present" means so a result does not change with the
day it is read.
"""

import re
from dataclasses import dataclass
from datetime import date

YEAR = r"(?:19|20)\d{2}"
# An optional month before a year: "Jan 2019", "March 2021", "03/2019".
MONTH = r"(?:[A-Za-zÇĞİÖŞÜçğıöşü]{3,9}\.?\s+|\d{1,2}[/.]\s*)?"
OPEN_END = r"present|now|current|today|halen|günümüz|devam"
SPAN = re.compile(
    rf"\b{MONTH}({YEAR})\s*(?:-|–|—|to|until|ile)\s*{MONTH}"
    rf"({YEAR}|{OPEN_END})\b",
    re.IGNORECASE,
)
STATED = re.compile(
    r"\b(\d{1,2}(?:[.,]5)?)\s*\+?\s*(?:years?|yrs?|yıl)\b", re.IGNORECASE
)
# A span longer than this is a typing slip, not a career.
LONGEST_SPAN = 50
# The years of a degree are not years of experience: a column that holds one
# of these words is a study, not a job. The format set of 2026-11-20 counted
# a master's degree as years of work; the first form of this rule then took
# "Scrum Master" for a degree (one CV of 262 in the golden and judge sets),
# so "master" and "bachelor" count only in the forms of a degree, and a
# column that names a job (an intern or an assistant at a university) is a
# job and is counted.
STUDY_WORDS = re.compile(
    r"\b(?:bsc|msc|b\.sc|m\.sc|phd|mba|bachelors?|master['\u2019]s"
    r"|masters degree|master of|degree|diploma|university|college|school"
    r"|lisans|y\u00fcksek lisans|doktora|\u00fcniversite\w*|okul\w*)\b",
    re.IGNORECASE,
)
JOB_WORDS = re.compile(
    r"\b(?:intern|assistant|engineer|developer|manager|analyst|designer"
    r"|specialist|consultant|scientist|architect|administrator|director"
    r"|officer|technician|coordinator|supervisor|representative"
    r"|accountant|nurse|teacher|lecturer|professor|researcher|scrum master"
    r"|stajyer|asistan|m\u00fchendis|uzman|m\u00fcd\u00fcr)\b",
    re.IGNORECASE,
)
STUDY_CAPS = re.compile(r"\b(?:BA|MA|BS|MS|BEng|MEng)\b")
# A layout that reads as plain text puts two columns on one line, a run of
# spaces or a tab apart.
COLUMN_GAP = re.compile(r"\s{3,}|\t")


def is_study(text: str, start: int) -> bool:
    """Tell whether the date span that starts at `start` is a study.

    The column of the line that holds the span is read, not the whole
    line, so a job beside a degree in a two-column layout still counts.
    """
    begin = text.rfind("\n", 0, start) + 1
    end = text.find("\n", start)
    line = text[begin : len(text) if end == -1 else end]
    position = start - begin
    offset = 0
    for column in COLUMN_GAP.split(line):
        found = line.find(column, offset)
        offset = found + len(column)
        if found <= position < offset:
            studies = STUDY_WORDS.search(column) or STUDY_CAPS.search(column)
            return bool(studies) and not JOB_WORDS.search(column)
    return False


@dataclass(frozen=True)
class Shown:
    """The years a CV shows and where the number came from."""

    years: float
    how: str


def spans_in(text: str, today: date) -> list[tuple[int, int]]:
    """Find the (start, end) year pairs of the date spans in a text."""
    found = []
    for match in SPAN.finditer(text):
        start = int(match.group(1))
        word = match.group(2)
        end = int(word) if word.isdigit() else today.year
        if is_study(text, match.start()):
            continue
        if start <= end and end - start <= LONGEST_SPAN:
            found.append((start, end))
    return found


def union_years(spans: list[tuple[int, int]]) -> int:
    """Count the years the spans cover, overlapping years once."""
    total = 0
    reach = None
    for start, end in sorted(spans):
        if reach is None or start > reach:
            total += end - start
            reach = end
        elif end > reach:
            total += end - reach
            reach = end
    return total


def years_shown(text: str, today: date | None = None) -> Shown | None:
    """Return the years a CV shows, or None when it shows none.

    Args:
        text: The identity-free CV text.
        today: What "present" means; the day of the call when not given.
    """
    today = today or date.today()
    spans = spans_in(text, today)
    figures = [
        float(m.group(1).replace(",", ".")) for m in STATED.finditer(text)
    ]
    from_dates = float(union_years(spans))
    from_figures = max(figures, default=0.0)
    if from_dates == 0 and from_figures == 0:
        return None
    if from_dates >= from_figures:
        first = min(s for s, _ in spans)
        last = max(e for _, e in spans)
        return Shown(from_dates, f"dates from {first} to {last}")
    return Shown(from_figures, f"stated as {from_figures:g} years")


def describe(shown: Shown | None, asked: int | None = None) -> str:
    """Write what the CV shows as one sentence for a model to read.

    Args:
        shown: The count of `years_shown`, or None when the CV shows none.
        asked: The years a requirement asks for; when the count falls
            short of it the sentence says how such a CV is judged, because
            a model that is only told the numbers calls it not met.
    """
    if shown is None:
        return (
            "The CV gives no dates and no number of years, so a requirement "
            "of years cannot be checked."
        )
    text = (
        f"Counted by the program from the CV: {shown.years:g} years "
        f"({shown.how})."
    )
    if asked and shown.years < asked:
        text += (
            f" That is fewer than the {asked} years asked: a skill the CV "
            'shows for fewer years than asked is "partial", not '
            '"not_met".'
        )
    return text
