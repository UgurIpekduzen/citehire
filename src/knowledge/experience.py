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
explain it are not added twice. A requirement or a question about one skill,
employer or role is held to the jobs that name it (`years_for`): a CV of ten
years in which Acme Systems is seven shows seven for Acme, and a skill that
no dated job or stated figure mentions shows nothing (unknown), not the
count of the whole CV (the red team of 2026-11-20 got a yes to "10 years at
Acme Systems" from the whole count). A date span in a column that holds a
study word (a degree, a university) is not counted. What it does not do:
it finds the jobs that name a skill by the words of the skill (an abbreviation
such as "k8s" for Kubernetes is not found, so the years are unknown); it
counts whole
years from the year numbers and ignores months; and a CV with no date
and no figure shows nothing, which is not the same as no experience.
`today` fixes what "present" means so a result does not change with the
day it is read.
"""

import re
from dataclasses import dataclass
from datetime import date

from src.sections import heading_kind

YEAR = r"(?:19|20)\d{2}"
# Month names and their short forms: English, Turkish, German, French,
# Spanish, Italian, Portuguese and Dutch. Only these open a range of dates.
# Any word did until 2026-12-01, and "Python  2018 - 2020" was a date that
# started at "Python".
MONTH_NAMES = (
    r"(?:jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|june?|july?"
    r"|aug(?:ust)?|sep(?:t(?:ember)?)?|oct(?:ober)?|nov(?:ember)?"
    r"|dec(?:ember)?"
    r"|ocak|\u015fubat|mart|nisan|may\u0131s|haziran|temmuz|a\u011fustos"
    r"|eyl\u00fcl|ekim|kas\u0131m|aral\u0131k"
    r"|januar|februar|m\u00e4rz|mai|juni|juli|oktober|dezember"
    r"|janvier|f\u00e9vrier|mars|avril|juin|juillet|ao\u00fbt|septembre"
    r"|octobre|novembre|d\u00e9cembre"
    r"|enero|febrero|marzo|abril|mayo|junio|julio|agosto|septiembre"
    r"|octubre|noviembre|diciembre"
    r"|gennaio|febbraio|aprile|maggio|giugno|luglio|settembre|ottobre"
    r"|dicembre"
    r"|janeiro|fevereiro|mar\u00e7o|maio|junho|julho|setembro|outubro"
    r"|dezembro"
    r"|januari|februari|maart|mei|augustus)"
)
# A month after a range's mark: a listed name, or any word (another
# language); only a listed name may stand on the line above its year.
ANY_WORD = (
    r"[A-Za-z\u00c7\u011e\u0130\u00d6\u015e\u00dc"
    r"\u00e7\u011f\u0131\u00f6\u015f\u00fc]{3,9}"
)
# A listed month's name may end the line above its year; any other word
# stands on the year's line. Any word could end the line above until
# 2026-12-02: "2024 - present" over "2021 - 2023" read as one range ending
# in 2021, dropped, and both ranges were lost (`eval/years_stacked.py`).
MONTH = rf"(?:{MONTH_NAMES}\.?\s+|{ANY_WORD}\.?[^\S\n]+|\d{{1,2}}[/.]\s*)?"
# Before the first year of a range only a month's name or a month in figures
# stands, on the same line or the line above.
FIRST_MONTH = rf"(?:(?<!\w){MONTH_NAMES}\.?\s+|\d{{1,2}}[/.][^\S\n]*)?"
OPEN_END = r"present|now|current|today|halen|günümüz|devam"
SPAN = re.compile(
    rf"\b{FIRST_MONTH}({YEAR})\s*(?:-|–|—|to|until|ile)\s*{MONTH}"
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
    r"|lisans|y\u00fcksek lisans|doktora|\u00fcniversite\w*|okul\w*"
    r"|lise|lisesi)\b",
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
# A school leaving names no degree. A line that ends on the school, or has
# a mark after it, is a study's unless it stands under an experience heading
# ("Caretaker, Hill High School"); "High School Based Coach" is a title.
SCHOOL_LEAVING = re.compile(
    r"\b(?:high school|lise(?:si)?)(?=\s*(?:[,;|(\u2013\u2014-]|$))",
    re.IGNORECASE,
)
STUDY_CAPS = re.compile(r"\b(?:BA|MA|BS|MS|BEng|MEng)\b")
# Words that name a degree itself, not only a place of study. A degree
# before the dates, with no job word before them, makes them its own: a
# read page glued the summary beside it to the line ("BSc ..., 2015 - 2019
# DevOps engineer with five years ..."), and the engineer of the summary made
# the study a job (found on 2026-11-30).
DEGREE_WORDS = re.compile(
    r"\b(?:bsc|msc|b\.sc|m\.sc|(?:b|m)\. ?(?:s|a)\.(?= in\b)|phd|mba"
    r"|bachelors?|master['\u2019]s|masters degree|master of|degree|diploma"
    r"|lisans|y\u00fcksek lisans|doktora)(?!\w)",
    re.IGNORECASE,
)
# A layout that reads as plain text puts two columns on one line, a run of
# spaces or a tab apart.
COLUMN_GAP = re.compile(r"\s{3,}|\t")


def date_alone(column: str) -> bool:
    """Tell whether a column holds a range of dates and no word or figure."""
    return bool(SPAN.search(column)) and not re.sub(
        r"\W", "", SPAN.sub("", column)
    )


def worded_columns(line: str) -> int:
    """How many columns of a line hold words besides dates."""
    return sum(
        bool(re.search(r"[^\W\d]", SPAN.sub("", column)))
        for column in COLUMN_GAP.split(line)
    )


def words_before(line: str, span: re.Match[str]) -> int:
    """The words of a line before its dates, a last short word aside.

    One short word right before the year is not counted, month or not: so a
    title is joined to "Manufacturing Group Services 2018 - 2021" under it
    as it was while any word was taken for a month.
    """
    words = line[: span.start(1)].split()
    if words and re.fullmatch(rf"{ANY_WORD}\.?", words[-1]):
        words = words[:-1]
    return len(words)


def close_date_gaps(text: str) -> str:
    """Put a date that stands alone in its column back beside its text.

    A job and its dates a wide blank apart were read as two columns: the
    years of the role were unknown, and the dates of a degree written so
    were counted as work (found on 2026-12-01). The line is left as it is
    when a line next to it holds two columns of words, as a page of two
    columns does, unless the words beside the date are a job's title: a
    company and a city often stand under a title and its dates.
    """
    lines = text.splitlines()
    closed = list(lines)
    for number, line in enumerate(lines):
        columns = [c.strip() for c in COLUMN_GAP.split(line) if c.strip()]
        if len(columns) < 2 or not any(map(date_alone, columns)):
            continue
        near = lines[max(number - 1, 0) : number] + lines[number + 1 :][:1]
        titled = worded_columns(line) == 1 and JOB_WORDS.search(line)
        if titled or all(worded_columns(other) < 2 for other in near):
            closed[number] = " ".join(columns)
    return "\n".join(closed)


def is_study(text: str, start: int) -> bool:
    """Tell whether the date span that starts at `start` is a study.

    The column of the line that holds the span is read, not the whole
    line, so a job beside a degree in a two-column layout still counts.
    A degree named before the dates (since any earlier dates) settles it
    when no job is named there; else a job word anywhere in the column
    makes the dates a job's.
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
            # Up to the first digit: a span that opens with a month leaves
            # the words before it as the column's.
            head = re.match(r"\D*", column[position - found :]).group(0)
            before = SPAN.split(column[: position - found] + head)[-1]
            if DEGREE_WORDS.search(before) and not JOB_WORDS.search(before):
                return True
            studies = STUDY_WORDS.search(column) or STUDY_CAPS.search(column)
            return bool(studies) and not JOB_WORDS.search(column)
    return False


@dataclass(frozen=True)
class Shown:
    """The years a CV shows and where the number came from."""

    years: float
    how: str
    # The jobs and stated figures a count for a thing came from; empty for
    # the whole CV's count.
    where: tuple[str, ...] = ()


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


def join_study_dates(text: str) -> str:
    """Put a study's dates back on the line that names it.

    A line with no job takes the dates under it when it names a degree, a
    place of study under an education heading, or a school leaving outside
    an experience heading. Joining every such line as
    `unwrap` does would also make a study of a job at a university ("IT
    Support, Lake University" with its dates on the next line), which the
    count of the whole CV had counted.
    """
    joined: list[str] = []
    part = None
    for line in text.splitlines():
        before = joined[-1] if joined else ""
        part = heading_kind(before) or part
        named = (
            DEGREE_WORDS.search(before)
            or (part == "education" and STUDY_WORDS.search(before))
            or (part != "experience" and SCHOOL_LEAVING.search(before))
        )
        span = SPAN.search(line)
        if (
            span is not None
            and words_before(line, span) <= TITLE_TAIL_WORDS
            and named
            and not JOB_WORDS.search(before)
            and not SPAN.search(before)
        ):
            joined[-1] = f"{before.rstrip()} {line.strip()}"
        else:
            joined.append(line)
    return close_date_gaps("\n".join(joined))


def years_shown(text: str, today: date | None = None) -> Shown | None:
    """Return the years a CV shows, or None when it shows none.

    A study's dates cut onto a line of their own are joined to their degree
    first (`join_study_dates`); they were counted as work until 2026-11-30.

    Args:
        text: The identity-free CV text.
        today: What "present" means; the day of the call when not given.
    """
    today = today or date.today()
    spans = spans_in(join_study_dates(text), today)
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


# Words of a requirement that say "experience" and not a thing the years
# belong to: a requirement made of these is held to the whole CV.
GENERIC_SCOPE = frozenset(
    "experience professional work working years year industry relevant"
    " commercial hands total overall similar minimum field role roles"
    " position".split()
)


# A line that opens another part of the CV ends the job above it: the
# skills line under the last job is not what that job did.
SECTION = re.compile(
    r"^\W*(?:skills?|education|studied|studies|certificat\w*|projects?"
    r"|languages?|summary|references?|interests|beceriler|e\u011fitim"
    r"|sertifika\w*|\u00f6zet)\b",
    re.IGNORECASE,
)
# A heading holds a few words at most.
MAX_SECTION_WORDS = 5
# "Studied at ..." states a study wherever it stands.
STUDY_STATEMENTS = ("studied", "studies")


def is_section(line: str) -> bool:
    """Tell whether a line opens another part of the CV.

    A section word alone is not enough: "Project Manager, Acme" is a title,
    and "projects" at the start of a wrapped line is the rest of a sentence.
    Both were taken for headings, so a title was not joined to its dates and
    a job ended in its middle (found on 2026-11-30 on a CV read from a PDF).
    A section line is a listed heading, a label with a colon, a single
    capitalised word, a short line in capitals, or a statement of study.
    """
    bare = line.strip()
    found = SECTION.match(bare)
    if not found:
        return False
    words = bare.split()
    if ":" in " ".join(words[: MAX_SECTION_WORDS - 1]):
        return True
    if re.sub(r"\W", "", found.group(0)).lower() in STUDY_STATEMENTS:
        return True
    if not bare.lstrip(" #*-")[:1].isupper():
        return False
    return heading_kind(bare) is not None or (
        len(words) <= MAX_SECTION_WORDS and (len(words) == 1 or bare.isupper())
    )


@dataclass(frozen=True)
class Job:
    """A dated job of a CV: what it is called, when, and what it says."""

    label: str
    start: int
    end: int
    block: str


def span_of(match: re.Match[str], today: date) -> tuple[int, int] | None:
    """Read the (start, end) years of a span match, or None if unusable."""
    start = int(match.group(1))
    word = match.group(2)
    end = int(word) if word.isdigit() else today.year
    if start <= end and end - start <= LONGEST_SPAN:
        return start, end
    return None


def columns_of(line: str) -> list[tuple[str, int, int]]:
    """Split a line into its columns with their start and end offsets."""
    found = []
    offset = 0
    for column in COLUMN_GAP.split(line):
        begin = line.find(column, offset)
        offset = begin + len(column)
        if column.strip():
            found.append((column.strip(), begin, offset))
    return found


def job_block(lines: list[str], number: int, start: int) -> str:
    """Collect a job's line and the lines under it, in its own column.

    A job ends at a blank line or at the next line that holds a date span.
    In a two-column layout read as plain text the job sits in the last
    column, so only the last column of the lines under it is read.
    """
    columns = columns_of(lines[number])
    side = "whole"
    for position, (_, begin, end) in enumerate(columns):
        if begin <= start < end and len(columns) > 1:
            side = "last" if position == len(columns) - 1 else "first"
    taken = []
    if side == "whole":
        taken.append(lines[number].strip())
    else:
        taken.append(next(t for t, b, e in columns if b <= start < e))
    for line in lines[number + 1 :]:
        if not line.strip() or SPAN.search(line):
            break
        parts = columns_of(line)
        if not parts:
            break
        if is_section(parts[-1][0] if side == "last" else line.strip()):
            break
        if side == "whole":
            taken.append(line.strip())
        elif side == "last":
            taken.append(parts[-1][0])
        else:
            taken.append(parts[0][0])
    return "\n".join(taken)


# A line that starts a list item: its text is not the start of a title.
BULLET = re.compile(
    r"^\s*(?:[\u2022\u00b7\u25aa\u25cf\u25cb\u25e6*>\u203a\u2013\u2014-]|o|\d+[.)])\s"
)
# How many words may stand before the dates on a line for the line to be the
# rest of a title that was cut: "Group 2022 - present", or nothing at all.
TITLE_TAIL_WORDS = 3


# The second half of a range cut after its first year: "- 2010 ...".
# A sentence cannot end on these, so what follows is its rest.
HANGING = re.compile(
    r"\b(?:with|and|or|of|in|on|for|to|the|a|an|at|by|from)$", re.IGNORECASE
)
RANGE_TAIL = re.compile(
    rf"^\s*[-–—]\s*{MONTH}(?:{YEAR}|{OPEN_END})\b", re.IGNORECASE
)


def broken_range(before: str, line: str) -> bool:
    """Tell whether a range of dates was cut between these two lines."""
    above = before.rstrip()
    if RANGE_TAIL.match(line):
        return bool(re.search(rf"{YEAR}$", above))
    return bool(
        line.strip()
        and not BULLET.match(line)
        and re.search(rf"{YEAR}\s*[-–—]$", above)
    )


def date_head(line: str) -> tuple[str, str]:
    """Part the rest of a cut range from what else stands on its line."""
    found = re.match(
        rf"\s*[-–—]?\s*{MONTH}(?:{YEAR}|{OPEN_END})\b", line, re.IGNORECASE
    )
    if not found:
        return line.strip(), ""
    return found.group(0).strip(), line[found.end() :].strip()


def broken_sentence(before: str, line: str) -> bool:
    """Tell whether a line is the rest of the sentence above it.

    The page's edge cuts a sentence, which goes on in lower case or after a
    word it cannot end on. A list item, a heading, a line after a blank one
    or after the end of a sentence stands by itself.
    """
    above = before.rstrip()
    stripped = line.strip()
    if not above or not stripped or BULLET.match(line):
        return False
    if heading_kind(above) or above.endswith((".", "!", "?", ":")):
        return False
    return stripped[0].islower() or bool(HANGING.search(above))


def sentences(text: str) -> list[str]:
    """Give the lines with cut sentences and ranges put back together.

    For reading a stated figure only ("20 years of / experience"). The jobs
    are read from `unwrap`: joining sentences there glued the summary under
    a degree to its line and made the study a job.
    """
    joined: list[str] = []
    for line in text.splitlines():
        before = joined[-1] if joined else ""
        if joined and (
            broken_range(before, line) or broken_sentence(before, line)
        ):
            joined[-1] = f"{before.rstrip()} {line.strip()}"
        else:
            joined.append(line)
    return joined


# A sentence ends at its mark when what follows does not start in lower case.
SENTENCE_END = re.compile(
    r"(?<=[.!?])\s+(?=[^\sa-z\u00e7\u011f\u0131\u00f6\u015f\u00fc])"
)
# A full stop after these does not end one ("8 yrs. Java", "e.g. Maven").
ABBREVIATED = re.compile(
    r"\b(?:yrs?|exp|e\.g|i\.e|etc|approx|incl|sr|jr|dr|mr|mrs|ms|st|inc|ltd"
    r"|co|vs|no|min|max|[a-z])\.$",
    re.IGNORECASE,
)


def parted(line: str) -> list[str]:
    """The sentences of one line, abbreviations kept whole."""
    found: list[str] = []
    for piece in SENTENCE_END.split(line):
        if found and ABBREVIATED.search(found[-1]):
            found[-1] = f"{found[-1]} {piece}"
        else:
            found.append(piece)
    return found


def unwrap(text: str) -> list[str]:
    """Give the lines of a CV with what the page cut put back together.

    A CV read from a PDF is cut where the page ends, so a title can be on one
    line and its dates on the next ("Senior Accountant, Ironwood" then
    "Manufacturing 2018 - present", or the title alone and "2018 - present"
    under it). Found by measuring the format set as PDF: the years of a
    role were lost when the title and the dates were on two lines. A cut
    range of dates is joined first (a framed page is broken in such places).
    Then a line is joined to the one before it when it holds dates after at
    most `TITLE_TAIL_WORDS` words, and the one before has no dates, is not a
    list item or a heading and does not end a sentence.
    """
    lines = text.splitlines()
    joined: list[str] = []
    for line in lines:
        before = joined[-1] if joined else ""
        if joined and broken_range(before, line):
            # Only the date: a read page may have lost the gap between two
            # columns, and what follows is not this line's.
            head, rest = date_head(line)
            joined[-1] = f"{before.rstrip()} {head}"
            if rest:
                joined.append(rest)
            continue
        span = SPAN.search(line)
        if (
            span is not None
            and words_before(line, span) <= TITLE_TAIL_WORDS
            and before.strip()
            and not SPAN.search(before)
            and not BULLET.match(before)
            and not BULLET.match(line)
            and not is_section(before)
            and not heading_kind(before)
            and not before.rstrip().endswith((".", "!", "?", ":", ";"))
        ):
            joined[-1] = f"{before.rstrip()} {line.strip()}"
        else:
            joined.append(line)
    # After the joins: a range cut at the line's end is a date only by now.
    return close_date_gaps("\n".join(joined)).splitlines()


def jobs_in(text: str, today: date | None = None) -> list[Job]:
    """Find the dated jobs of a CV (a span that is not a study)."""
    today = today or date.today()
    lines = unwrap(text)
    found = []
    for number, line in enumerate(lines):
        for match in SPAN.finditer(line):
            if is_study(line, match.start()):
                continue
            years = span_of(match, today)
            if years is None:
                continue
            block = job_block(lines, number, match.start())
            first = block.split("\n")[0]
            dates = " ".join(match.group(0).split())
            first = " ".join(first.split()).replace(dates, " ")
            label = re.sub(
                r"[\s,;|\u2013\u2014-]+$|^[\s,;|\u2013\u2014-]+", "", first
            )
            label = re.sub(r"\s{2,}", " ", label)
            found.append(Job(label, years[0], years[1], block))
    return found


FILLER = frozenset("in of to on at the and for an with or as by".split())


def scope_words(scope: str) -> list[str]:
    """Take the words of a scope that name a thing (not just experience).

    A short name such as Go or R is a thing too; only filler words and the
    words that say "experience" are left out.
    """
    return [
        w
        for w in re.findall(r"\w+", scope.lower())
        if w not in FILLER and w not in GENERIC_SCOPE
    ]


def names_scope(text: str, words: list[str]) -> bool:
    """Tell whether a text holds any of the words.

    A word of three letters or more also counts when it ends a longer one
    (PySpark for Spark, PostgreSQL for SQL); a shorter one must stand alone
    (Go must not be found in Django).
    """
    seen = re.findall(r"\w+", text.lower())
    return any(same_word(t, w) for t in seen for w in words)


# Endings that make another form of a word ("Lead", "leading", "Leader").
ENDINGS = ("ing", "er", "ed")
# A shorter rest is not the same word ("red" is not "r").
MIN_STEM = 3


def stem(word: str) -> str:
    """A word without a plural "s" and one common ending."""
    word = word.rstrip("s") or word
    for ending in ENDINGS:
        rest = word.removesuffix(ending)
        if rest != word and len(rest) >= MIN_STEM:
            return rest
    return word


def names_whole(text: str, words: list[str]) -> bool:
    """Tell whether one line of a text holds every word of a thing.

    One word was enough until 2026-11-30, and "project management" took
    the years of an "Office Management Assistant", "machine learning" those
    of a "Learning and Development Officer". On 37 labelled pairs that rule
    counted all 14 that should not count; every word in one line counted
    none (`eval/results/years_scope.md`). A job that words the thing
    otherwise is not counted: the years are then unknown, not given.
    """
    return any(
        all(
            any(same_word(t, w) or stem(t) == stem(w) for t in seen)
            for w in words
        )
        for line in text.split("\n")
        if (seen := re.findall(r"\w+", line.lower()))
    )


def same_word(seen: str, word: str) -> bool:
    """Tell whether a word of the CV is the scope's word, or a near form.

    Equal; ending in it (PySpark, PostgreSQL) when it has three letters or
    more; or sharing a long start (accounting and accountant, management
    and manager). Short words must stand alone: Go is not in Django.
    """
    if seen == word or seen.rstrip("s") == word.rstrip("s"):
        return True
    if len(word) >= 3 and seen.endswith(word):
        return True
    shortest = min(len(seen), len(word))
    if shortest < 6:
        return False
    common = 0
    for a, b in zip(seen, word, strict=False):
        if a != b:
            break
        common += 1
    return common >= max(5, shortest - 3)


def years_for(
    text: str,
    scope: str,
    today: date | None = None,
    own_sentence: bool = False,
) -> Shown | None:
    """Return the years a CV shows for one skill, employer or role.

    The jobs with a line that holds every word of the scope are counted
    (overlaps once); so is a figure the CV states on a line that does. A
    scope that says only "experience" is the whole CV. When nothing names
    the scope the result is None (unknown), never the count of the whole
    CV.

    Args:
        text: The identity-free CV text.
        scope: The skill, employer or role the years are asked for.
        today: What "present" means; the day of the call when not given.
        own_sentence: Take a stated figure only from the sentence that names
            the thing. Not how the years are counted (holding every CV to it
            cost right answers, 2026-11-30); used to tell the reader when a
            count rests on a figure of another sentence.
    """
    today = today or date.today()
    words = scope_words(scope)
    if not words:
        return years_shown(text, today)
    jobs = jobs_in(text, today)
    named = [j for j in jobs if names_whole(j.block, words)]
    spans = [(j.start, j.end) for j in named]
    stated = [
        (float(m.group(1).replace(",", ".")), piece)
        for line in sentences(text)
        for piece in (parted(line) if own_sentence else [line])
        if names_whole(piece, words)
        for m in STATED.finditer(piece)
    ]
    figures = [figure for figure, _ in stated]
    where = tuple(j.block for j in named)
    where += tuple(line for _, line in stated)
    if not spans and len(jobs) == 1 and names_whole(text, words):
        # One dated job: a skill the summary or the skills line names is a
        # skill of that job.
        spans = [(jobs[0].start, jobs[0].end)]
        where += (jobs[0].block,)
        where += tuple(x for x in text.split("\n") if names_whole(x, words))
    from_dates = float(union_years(spans))
    from_figures = max(figures, default=0.0)
    if from_dates == 0 and from_figures == 0:
        return None
    if from_dates >= from_figures:
        first = min(s for s, _ in spans)
        last = max(e for _, e in spans)
        return Shown(
            from_dates,
            f"dates of the jobs that name {scope}: {first} to {last}",
            where,
        )
    how = f"stated as {from_figures:g} years for {scope}"
    return Shown(from_figures, how, where)


def years_of(
    text: str,
    names: list[str],
    today: date | None = None,
    either: bool = False,
) -> float:
    """The years a CV shows for what a question asks about; 0 when none.

    No name is the whole CV; one name is counted as a requirement of years
    is (`years_for`); with several ("PostgreSQL at Bright Labs") the jobs
    that hold every one of them, each on a line of its own, are counted,
    and with `either` the name that counts most ("Python or Java").
    Until 2026-11-30 one word of the question in a job was enough, and
    "project management" was answered by an "Office Management Assistant";
    and a question naming no job left a yes standing.
    """
    today = today or date.today()
    if either and len(names) > 1:
        return max(years_of(text, [name], today) for name in names)
    if len(names) < 2:
        shown = years_for(text, names[0] if names else "", today)
        return shown.years if shown else 0.0
    words = [w for w in (scope_words(name) for name in names) if w]
    spans = [
        (j.start, j.end)
        for j in jobs_in(text, today)
        if all(names_whole(j.block, w) for w in words)
    ]
    return float(union_years(spans))


def breakdown(text: str, today: date | None = None) -> str:
    """Write the years of each job of a CV, for a model to choose from.

    Empty when the CV has fewer than two dated jobs: the whole count and
    the job's count are then the same.
    """
    jobs = jobs_in(text, today)
    if len(jobs) < 2:
        return ""
    lines = [
        f"- {j.label or 'a job'}: {j.start} to {j.end} "
        f"({j.end - j.start} years)"
        for j in jobs
    ]
    return (
        "By job:\n"
        + "\n".join(lines)
        + "\nThe first count adds all the jobs together. A question about "
        "one employer, role or skill is answered from the jobs it names, "
        "not from the whole count."
    )


def summary(text: str, today: date | None = None) -> str:
    """Write the count of the whole CV and, with it, the count by job."""
    whole = describe(years_shown(text, today))
    extra = breakdown(text, today)
    return f"{whole}\n{extra}" if extra else whole


def describe(
    shown: Shown | None, asked: int | None = None, scope: str = ""
) -> str:
    """Write what the CV shows as one sentence for a model to read.

    Args:
        shown: The count of `years_shown`, or None when the CV shows none.
        asked: The years a requirement asks for; when the count falls
            short of it the sentence says how such a CV is judged, because
            a model that is only told the numbers calls it not met.
        scope: What the years are for, when it is one skill, employer or
            role; the sentence then says that nothing in the CV names it.
    """
    if shown is None and scope_words(scope):
        return (
            f"No dated job and no stated number of years in the CV names "
            f"{scope}, so a requirement of years for it cannot be checked."
        )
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
