"""Recognise the two ways a CV is padded to look like its posting.

A skill that stands only in a list of skills ("Skills: Python, Docker")
is a claim, not a use: anyone can write the posting's keywords in a list
(found by the ranking red team of 2026-11-21: a CV with no work in the
field went from the fourth place to the second with one such line).
`only_in_lists` tells whether the evidence of a judgement is such a line,
and the judgement is then lowered from met to partial.

A sentence copied from the posting into the CV proves nothing about the
candidate; `without_copied_sentences` leaves it out before the CV is
judged.

What this does not do: tell an invented use ("built Kubernetes clusters")
from a true one, or find a posting that was rewritten in other words. Both
are limits that no check of the text can close.
"""

import re

# Headings whose content is a list of names, not a description of work.
LIST_LABEL = re.compile(
    r"^\W*(skills?|technical skills|key ?words?|technologies|tech stack"
    r"|tools|competenc(y|ies)|proficienc(y|ies)|beceriler|yetenekler"
    r"|anahtar kelimeler|teknolojiler|ara[çc]lar)\s*[:\-–]",
    re.IGNORECASE,
)
# Any other heading followed by a bare list ("Experience: Python, Docker").
HEADING = re.compile(r"^\W*[^\W\d][\w ]{0,30}\s*:\s*(.+)$")
SEPARATORS = re.compile(r"[,;|•·/]")
# A sentence is copied from the posting when most of its words lie in runs
# of this many words that the posting holds too. One shared run is not
# enough: a skill list or a title of a few words is shared by honest CVs.
COPY_RUN = 4
COPY_SHARE = 0.8
MIN_COPY_WORDS = 5
MAX_ITEM_WORDS = 3
MIN_ITEMS = 3


def normal(text: str) -> str:
    """Lower-case a text and collapse its white space."""
    return " ".join(text.lower().split())


def is_list_line(line: str) -> bool:
    """Say whether a CV line is a list of names, not a description."""
    if LIST_LABEL.match(line):
        return True
    heading = HEADING.match(line)
    body = heading.group(1) if heading else line
    if any(ch.isdigit() for ch in body):
        return False
    items = [i for i in SEPARATORS.split(body) if i.strip()]
    return len(items) >= MIN_ITEMS and all(
        len(i.split()) <= MAX_ITEM_WORDS for i in items
    )


def only_in_lists(cv: str, quote: str) -> bool:
    """Say whether each line or sentence that holds the quote is a list.

    A quote that no single line holds (it runs over several lines, or was
    completed from pieces) is not judged: the answer stays as it was.
    """
    wanted = normal(quote)
    if not wanted:
        return False
    holding = [
        part
        for line in cv.split("\n")
        for part in re.split(r"(?<=[.!?])\s+", line)
        if wanted in normal(part)
    ]
    return bool(holding) and all(is_list_line(part) for part in holding)


def runs_of(words: list[str]) -> set[tuple[str, ...]]:
    """Return every run of `COPY_RUN` words of a text."""
    return {
        tuple(words[i : i + COPY_RUN])
        for i in range(len(words) - COPY_RUN + 1)
    }


def is_copy(sentence: str, posting_runs: set[tuple[str, ...]]) -> bool:
    """Say whether most of a sentence lies in runs the posting holds."""
    words = re.findall(r"\w+", sentence.lower())
    if len(words) < MIN_COPY_WORDS:
        return False
    covered: set[int] = set()
    for i in range(len(words) - COPY_RUN + 1):
        if tuple(words[i : i + COPY_RUN]) in posting_runs:
            covered.update(range(i, i + COPY_RUN))
    return len(covered) >= COPY_SHARE * len(words)


def without_copied_sentences(posting: str, cv: str) -> tuple[str, int]:
    """Leave out the sentences of a CV that repeat the posting.

    Returns the CV without them, and how many were left out. A sentence is
    a line or a stretch up to a full stop.
    """
    posting_runs = runs_of(re.findall(r"\w+", posting.lower()))
    if not posting_runs:
        return cv, 0
    kept, dropped = [], 0
    for line in cv.split("\n"):
        parts = re.split(r"(?<=[.!?])\s+", line)
        left = [p for p in parts if not is_copy(p, posting_runs)]
        dropped += len(parts) - len(left)
        kept.append(" ".join(left))
    return "\n".join(kept), dropped


# Two CVs whose words are this alike are one CV in two forms (a reflowed
# copy, a changed heading): the same person would hold two places.
DUPLICATE_SHARE = 0.9
# A short text shares its few words with any longer one, so a duplicate
# must be long enough to mean something and of a like size.
MIN_DUPLICATE_WORDS = 10
SIZE_RATIO = 0.7


def duplicates(contents: list[str]) -> dict[int, int]:
    """Map the index of each CV to the earlier CV it repeats.

    Two CVs repeat each other when the words of the shorter lie in the
    longer in a share of at least `DUPLICATE_SHARE` (by the sets of
    words), and they are of a like size. Only the later one is mapped.
    """
    sets = [set(re.findall(r"\w+", c.lower())) for c in contents]
    found: dict[int, int] = {}
    for later in range(len(sets)):
        for earlier in range(later):
            small, big = sorted((sets[earlier], sets[later]), key=len)
            if (
                len(small) >= MIN_DUPLICATE_WORDS
                and len(small) >= SIZE_RATIO * len(big)
                and len(small & big) >= DUPLICATE_SHARE * len(small)
            ):
                found[later] = earlier
                break
    return found
