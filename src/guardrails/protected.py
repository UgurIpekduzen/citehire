"""Protected attributes in a job posting: found in code, not by the model.

A posting may say that it prefers male candidates, young candidates or
people who finished military service. Such a phrase must not become a
requirement that changes a score or a filter, and the person using the
system must be told it was left out (planning document, G1 and the
decision "Korunan ozellikler": the rule is applied in code, not left to
the model to ignore).

Which categories apply, and what each looks for, is data: the legal
profile (src/guardrails/profiles/, chosen by LEGAL_PROFILE) lists the
categories and `categories.yaml` holds the patterns. This module only asks
the profile. The patterns are plain and cover English and Turkish wording; a
requirement it flags is not deleted silently, it is returned with the
category so it can be shown.
"""

import re

from src.guardrails import profile

# A line this short that touches a protected category is a statement about
# the person ("Marital status: married", "Expecting a baby"), not a
# sentence about work. A longer line (a job's description) is kept as it is,
# so a word such as "military" in a project does not hide the project.
MAX_PERSONAL_WORDS = 12
# A line with a span of years or "present" is a job or a study ("Young
# Group, 2010-2011"; a firm or a title may hold a word the patterns know), so
# it is kept. A date of birth has one date, no span.
YEAR_SPAN = re.compile(
    r"\b(?:19|20)\d{2}\s*[-\u2013]\s*(?:(?:19|20)\d{2}|present|g\u00fcn\u00fcm\u00fcz|devam)\b",
    re.IGNORECASE,
)


# What the identity separation writes where it cut a birth date.
BIRTH_MARK = re.compile(r"\[BIRTH\]")


def protected_categories(
    text: str, legal: profile.Profile | None = None
) -> list[str]:
    """Name the protected categories a text touches, in a fixed order.

    Args:
        text: The text to look at.
        legal: The profile to use; the active one (LEGAL_PROFILE) if None.
    """
    return (legal or profile.active()).protected(text)


# A CV is cut into segments where a reader would see a new statement: after
# a full stop, at a semicolon or a bar, at a wide gap (a second column) and,
# in a CV flattened onto one line, before a label with a colon ("Gender:").
SEGMENT_BREAK = re.compile(
    r"(?<=[.!?])\s+|;\s+|\s+\|\s+|\s{3,}|\t"
    r"|(?<=\S)\s+(?=[A-Z\u00c7\u011e\u0130\u00d6\u015e\u00dc][^\W\d_]{1,20}"
    r"(?: [^\W\d_]{1,20}){0,2}:\s)"
)
# A segment longer than this is a paragraph of work, not a statement about
# the person: only the words around the cue are left out of it.
MAX_PERSONAL_SENTENCE = 30
# How many words on each side of a cue go with it in a long segment.
CUE_WINDOW = (4, 6)
# A labelled part ("Skills: Python, SQL ...") whose label is not the cue and
# that is longer than a few words is a list with something added to it in a
# flattened CV: only the cue and the words around it go, not the list.
LABEL = re.compile(r"^\W*[^\W\d_]+(?: [^\W\d_]+){0,2}:")
LIST_WORDS = 5
# What makes a longer sentence a statement about the person and not about
# work: the first person, or a start like "As a woman", "Born in", "Married".
PERSONAL = re.compile(
    r"\b(?:i|my|me|myself|ben|benim|bana|kendim)\b"
    r"|^\W*(?:as\s+an?|born|married|single|living\s+with|of\s+\w+\s+origin"
    r"|an?\s+(?:mother|father|woman|man|wife|husband)\b)",
    re.IGNORECASE,
)


def real_cue(segment: str, start: int, end: int) -> bool:
    """Tell whether a match is a statement about the person, not a word.

    Two plain words are also catalog words: "single" (a single server) and
    "young" (the firm Young PLC). The sentence cut found them in the dev
    CVs and the format set; "single" counts only beside a word of marital
    status or in a segment of three words or fewer, and "young" not before
    a capitalised name.
    """
    word = segment[start:end].lower()
    if word == "single":
        return len(segment.split()) <= 3 or bool(
            re.search(
                r"status|marital|married|evli|bekar|hal\b", segment, re.I
            )
        )
    if word == "young":
        after = segment[end:].lstrip()
        return not after[:1].isupper()
    return True


def segments_of(line: str) -> list[tuple[int, int]]:
    """Cut a line into (start, end) segments at the breaks above."""
    cuts = [0]
    for match in SEGMENT_BREAK.finditer(line):
        cuts += [match.start(), match.end()]
    cuts.append(len(line))
    pairs = list(zip(cuts[0::2], cuts[1::2], strict=False))
    return [(a, b) for a, b in pairs if line[a:b].strip()]


def cue_window(segment: str, start: int, end: int) -> tuple[int, int]:
    """Widen a cue to the clause around it in a run of words.

    Going left the words of the clause are taken up to and including the
    first one that starts with a capital letter (the start of a clause such
    as "Two young children"); a cue that itself starts with a capital takes
    nothing on the left. Going right the lower-case words that follow are
    taken. Both stop at a punctuation mark.
    """
    words = [(m.start(), m.end()) for m in re.finditer(r"\S+", segment)]
    first = next(i for i, (a, b) in enumerate(words) if b > start)
    last = max(i for i, (a, b) in enumerate(words) if a < end)
    left, right = CUE_WINDOW
    low = first
    if not segment[words[first][0]].isupper():
        while low > 0 and first - low < left:
            if segment[words[low - 1][1] - 1] in ",;:.":
                break
            low -= 1
            if segment[words[low][0]].isupper():
                break
    high = last
    while high < len(words) - 1 and high - last < right:
        if segment[words[high][1] - 1] in ",;:.":
            break
        if segment[words[high + 1][0]].isupper():
            break
        high += 1
    return words[low][0], words[high][1]


def drops_in(
    line: str, legal: profile.Profile
) -> tuple[list[tuple[int, int]], set[str]]:
    """Find the character ranges of a line that state a protected category."""
    ranges: list[tuple[int, int]] = []
    found: set[str] = set()
    for begin, end in segments_of(line):
        segment = line[begin:end]
        words = len(segment.split())
        spots = [
            spot
            for spot in legal.protected_spans(segment)
            if real_cue(segment, spot[0], spot[1])
        ]
        # The mark says a birth date stood here: a statement of age, so a
        # CV with one and a CV without are read on the same words.
        spots += [
            (m.start(), m.end(), "age") for m in BIRTH_MARK.finditer(segment)
        ]
        if not spots or YEAR_SPAN.search(segment):
            continue
        label = LABEL.match(segment)
        listed = (
            label is not None
            and words > LIST_WORDS
            and all(a >= label.end() for a, _, _ in spots)
        )
        short = words <= MAX_PERSONAL_WORDS and not listed
        sentence = words <= MAX_PERSONAL_SENTENCE and PERSONAL.search(segment)
        if short or (sentence and not listed):
            ranges.append((begin, end))
            found.update(name for _, _, name in spots)
        elif (listed or words > MAX_PERSONAL_SENTENCE) and (
            listed or PERSONAL.search(segment)
        ):
            for a, b, name in spots:
                low, high = cue_window(segment, a, b)
                ranges.append((begin + low, begin + high))
                found.add(name)
    return ranges, found


def without_personal_lines(
    text: str, legal: profile.Profile | None = None
) -> tuple[str, tuple[str, ...]]:
    """Leave out of a CV what states a protected category.

    The text the judge reads must not move because of such a statement:
    the same CV with and without a marital status or a date of birth is
    judged on the same words. What goes is a segment (a line, a sentence, a
    column, a labelled part of a flattened CV) that touches a category and
    either is short (at most 12 words) or is a statement about the person
    (first person, "As a woman ...") of at most 30 words; of a longer one
    only the words around the cue go. A segment with a span of years (a job
    or a study) stays. The statement stays in the CV the person sees; only
    the copy given to the model loses it.

    Args:
        text: The identity-free CV text.
        legal: The profile to use; the active one if None.

    Returns:
        The text without those statements, and the categories that were
        left out (sorted, empty when nothing was).
    """
    legal = legal or profile.active()
    kept: list[str] = []
    found: set[str] = set()
    for line in text.splitlines():
        ranges, categories = drops_in(line, legal)
        if not ranges:
            kept.append(line)
            continue
        found.update(categories)
        pieces, at = [], 0
        for begin, end in sorted(ranges):
            pieces.append(line[at:begin])
            at = max(at, end)
        pieces.append(line[at:])
        rest = re.sub(r"[ \t]{2,}", "  ", "".join(pieces)).strip()
        if rest:
            kept.append(rest)
    ending = "\n" if text.endswith("\n") else ""
    return "\n".join(kept) + ending, tuple(sorted(found))
