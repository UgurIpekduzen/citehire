"""Put a page's dates beside their jobs, as a second reading shows them.

A date that stands apart from its job on the page (at the right edge, or in
a column at the left) was written after all the jobs or left out by the OCR
model. A copy of the page with those rows joined (`page_rows.py`) is read a
second time, and only as a guide: for each range of dates there, the line
of its job is looked for in the first reading, and the range is moved there
from a line that holds dates alone, or added when the first reading lost it.

Nothing else of the second reading reaches the text. What is moved or added
is a range of dates and nothing more: years, figures, the listed names of a
month, an open end ("present") and the mark between them. So no word of the
second reading, a name or a contact read otherwise there, can enter the
CV; and the first reading's own lines stay as they were read, only a range
leaves a line of dates or is put at the end of a job's line.

A range is left where it is when it is not clear where it goes: its line in
the guide has fewer than `ANCHOR_WORDS` words besides it, no line or two
lines of the first reading hold those words equally well, that line goes
on from the line above (it starts with a small letter or a bullet: a job's
title does not; a range of a study was put on such a line of a three-column
page, 2026-12-02), the job's line already holds a range, the range already
stands on or next to the job's line, or it stands in the first reading on a
line with other words.

A range that is still apart afterwards is seen by `left_apart`: a line of
dates alone with no job's line before or after it, blank lines aside (dates
after the last duty, a run of dates). It marks the CV for a person to look
at and changes nothing; it was chosen on the study pages of
`eval/dates_apart.py` (2026-12-02), where a run of dates alone marked fewer.

What it does not do: read a page, judge whether a range is a job's or a
study's (the count does that), or mend a range that the first reading wrote
with other figures than the guide.
"""

import re
import unicodedata

from src.knowledge import experience

# The words besides the dates that tie a guide's line to a line of the first
# reading: a title and a firm have two or more.
ANCHOR_WORDS = 2
# The share of those words a line of the first reading must hold; the two
# readings may differ in a mark or an abbreviation.
ANCHOR_SHARE = 0.75
# Words that may stand in a range besides a listed month's name.
RANGE_WORDS = re.compile(
    rf"(?:{experience.MONTH_NAMES}|{experience.OPEN_END}|to|until|ile)\.?",
    re.IGNORECASE,
)


def line_words(text: str) -> set[str]:
    """The words of three letters or more, case and accents aside.

    The same reading of a word as `ocr.line_words`, kept here so that this
    module does not import the reader.
    """
    plain = unicodedata.normalize("NFKD", text.casefold().replace("ı", "i"))
    plain = "".join(c for c in plain if not unicodedata.combining(c))
    return set(re.findall(r"\w{3,}", plain))


def only_dates(text: str) -> bool:
    """Tell whether a text holds nothing but the parts of a range."""
    words = re.findall(r"[^\W\d_]+\.?", text)
    return all(RANGE_WORDS.fullmatch(word) for word in words)


def ranges_in(line: str) -> list[re.Match[str]]:
    """The ranges of dates of a line that hold nothing else."""
    return [
        m for m in experience.SPAN.finditer(line) if only_dates(m.group(0))
    ]


def key_of(match: re.Match[str]) -> tuple[str, str]:
    """A range as its first year and its end, case aside."""
    return match.group(1), match.group(2).casefold()


def dates_alone(line: str) -> bool:
    """Tell whether a line holds ranges and no other word or figure."""
    return bool(ranges_in(line)) and not re.sub(
        r"\W", "", experience.SPAN.sub("", line)
    )


def anchor(line: str) -> set[str]:
    """The words of a guide's line besides its dates."""
    return line_words(experience.SPAN.sub(" ", line))


def job_like(line: str) -> bool:
    """Tell whether a line may be a job's: words, no bullet, a capital."""
    plain = line.strip()
    return bool(
        plain
        and not dates_alone(plain)
        and not goes_on(plain)
        and line_words(plain)
    )


def neighbours(lines: list[str], at: int) -> tuple[str, str]:
    """The nearest lines before and after one, blank lines aside."""
    before = next(
        (lines[n] for n in range(at - 1, -1, -1) if lines[n].strip()), ""
    )
    after = next(
        (lines[n] for n in range(at + 1, len(lines)) if lines[n].strip()), ""
    )
    return before, after


def lonely(lines: list[str], at: int) -> bool:
    """Tell whether a line has no job's line on either side."""
    return not any(job_like(line) for line in neighbours(lines, at))


def left_apart(text: str) -> bool:
    """Tell whether a page's text holds a range of dates apart from any job.

    A line of dates alone counts when neither the line before it nor the
    line after it, blank lines aside, may be a job's line: the OCR model
    wrote the dates after the duties, or in a run of their own.
    """
    lines = text.splitlines()
    return any(
        dates_alone(line) and lonely(lines, n) for n, line in enumerate(lines)
    )


def goes_on(line: str) -> bool:
    """Tell whether a line continues another: a small letter or a bullet."""
    first = line.lstrip()[:1]
    return first.islower() or first in "-•*–·"


def job_line(lines: list[str], words: set[str]) -> int | None:
    """The one line of the first reading that holds a guide line's words."""
    shares = [len(words & line_words(line)) / len(words) for line in lines]
    best = max(shares, default=0.0)
    if best < ANCHOR_SHARE or shares.count(best) > 1:
        return None
    return shares.index(best)


def where(lines: list[str], key: tuple[str, str]) -> list[int]:
    """The lines that hold a range."""
    return [
        n
        for n, line in enumerate(lines)
        if any(key_of(m) == key for m in ranges_in(line))
    ]


def without_range(line: str, key: tuple[str, str]) -> str:
    """A line of dates less one range."""
    for match in ranges_in(line):
        if key_of(match) == key:
            return (line[: match.start()] + line[match.end() :]).strip()
    return line


def place_one(lines: list[str], guide_line: str) -> bool:
    """Move or add the range of one guide line; tell whether it changed.

    `lines` is changed in place.
    """
    found = ranges_in(guide_line)
    words = anchor(guide_line)
    if len(found) != 1 or len(words) < ANCHOR_WORDS:
        return False
    key = key_of(found[0])
    target = job_line(lines, words)
    if target is None or goes_on(lines[target]):
        return False
    if experience.SPAN.search(lines[target]):
        return False
    held = where(lines, key)
    if any(abs(n - target) <= 1 for n in held):
        return False
    if any(not dates_alone(lines[n]) for n in held):
        return False
    shown = found[0].group(0)
    if held:
        source = held[0]
        match = next(m for m in ranges_in(lines[source]) if key_of(m) == key)
        shown = match.group(0)
        lines[source] = without_range(lines[source], key)
    lines[target] = f"{lines[target].rstrip()} {shown}"
    return True


def placed(text: str, guide: str) -> tuple[str, int]:
    """Put the ranges of a page's first reading where the guide shows them.

    Args:
        text: The first reading of the page, as drawn.
        guide: The reading of the copy with its rows joined.

    Returns:
        The text with the ranges placed, and how many were moved or added.
    """
    lines = text.splitlines()
    moved = sum(place_one(lines, line) for line in guide.splitlines())
    if not moved:
        return text, 0
    # A line of dates emptied by the moves goes; a blank line stays.
    kept = [
        line
        for line, was in zip(lines, text.splitlines(), strict=True)
        if line.strip() or not was.strip()
    ]
    return "\n".join(kept), moved
