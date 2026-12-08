"""Find the names a posting lists in one line, for the extraction to add.

The model reads "Pandas, NumPy, SciPy, Scikit-Learn" or "(FastAPI,
Django/Flask, Pydantic)" and often keeps the first name or two. This module
reads such a list from the text itself: a run of names written with capital
letters and joined by commas, slashes or "and"/"or" ("ve"/"veya"). A run
inside brackets or after "such as", "e.g." or a colon is a list from two
names; anywhere else it takes three, so a phrase such as "Python and SQL" in
prose is left to the model.

A list in lower case is read in one place only: after a heading that names a
set ("data science fundamentals: statistics, time series forecasting, model
evaluation"), when the model took the heading for a skill.

What it does not do: it knows no skill. Another name written in lower case
("transformers", "pgvector") is not found, a list of fields of study or
degrees is skipped on purpose (those are alternatives, not requirements),
and the importance of a name is not decided here: the caller gives it the
importance of the item the line belongs to.
"""

import re

# Stands for the slash of a short pair while a line is read, as one letter of
# the name; it is as long as the slash, so the places in the line stay.
_HELD = "\u2044"
# "CI/CD", "UI/UX" and "TCP/IP" are one name each: two short all-capital
# halves. "Django/Flask" is two names.
_SHORT_PAIR = re.compile(r"(?<![\w/])([A-Z]{1,3})/([A-Z]{1,3})(?![\w/])")
# The lengths are capped because the pattern is tried from every letter: on
# one long word of a pasted posting it took 13 s (seen 2026-12-09). No name
# of a skill comes near the caps.
_WORD = rf"[A-Z0-9][\w+#\-{_HELD}]{{0,63}}(?:\.\w{{1,63}}){{0,6}}"
_NAME = rf"{_WORD}(?: {_WORD}){{0,2}}"
_JOIN = r"(?:\s*[,;/]\s*(?:(?:and|or|ve|veya)\s+)?|\s+(?:and|or|ve|veya)\s+)"
_RUN = re.compile(rf"{_NAME}(?:{_JOIN}{_NAME})+")
_SPLIT = re.compile(_JOIN)
# A bracket or a colon right before a list says its names are the members.
_CUE = re.compile(r"(?:\(|:)\s*$")
# Words that make the names after them examples of something wider.
_EXAMPLE = re.compile(
    r"(?:\bsuch as|\be\.g\.,?|\bi\.e\.,?|\bincluding|\blike|"
    r"\bgibi|\börneğin)\s*\(?\s*$",
    re.IGNORECASE,
)
# A line about studies lists alternatives, not skills.
_STUDY = re.compile(
    r"\b(?:degree|bachelor|master|ph\.?d|graduat\w*|universit\w*|faculty|"
    r"department|mezun\w*|lisans|fakülte\w*|bölüm\w*)",
    re.IGNORECASE,
)


# A heading that ends with one of these words names a set, so what follows its
# colon are members. "English: reading, writing, speaking" has no such word:
# those are ways of using one skill, not three skills.
_SET_WORD = re.compile(
    r"\b(?:fundamentals|skills|tools|technologies|concepts|techniques|"
    r"methods|areas|libraries|frameworks|platforms|konuları|"
    r"araçları|teknolojileri|yöntemleri)$",
    re.IGNORECASE,
)
# A heading of traits lists what a CV cannot show as a skill.
_TRAIT_HEADING = re.compile(
    r"\b(?:soft|personal|interpersonal|kişisel)\b", re.IGNORECASE
)
# A longer part is a clause, and a line with one is prose and not a list.
_MEMBER_WORDS = 4


def is_study(line: str) -> bool:
    """Tell whether a line speaks of a degree or a place of study."""
    return bool(_STUDY.search(line))


def pair_halves(name: str) -> tuple[str, str] | None:
    """Return the two halves of a short pair such as "CI/CD", or None."""
    match = _SHORT_PAIR.fullmatch(name.strip())
    return (match.group(1), match.group(2)) if match else None


def listed_names(line: str) -> list[tuple[int, str]]:
    """Return the names a line lists with where each list starts, or none.

    Args:
        line: One line of a posting (a bullet or a paragraph).
    """
    if _STUDY.search(line):
        return []
    found: list[tuple[int, str]] = []
    held = _SHORT_PAIR.sub(rf"\1{_HELD}\2", line)
    for run in _RUN.finditer(held):
        names = [
            n.strip().replace(_HELD, "/")
            for n in _SPLIT.split(run.group())
            if n.strip()
        ]
        if len(names) < 3 and not re.search(r"[,;]|\s\w+\s", run.group()):
            # "CAD/CAM": one name written with a slash, not a list.
            continue
        before = line[: run.start()]
        if _EXAMPLE.search(before):
            continue
        cued = bool(_CUE.search(before))
        # A pair stays one name, but it counts for two when the line is
        # tried as a list: "Docker and CI/CD" was left to the model, which
        # skipped it (seen 2026-12-08).
        count = len(names) + sum(bool(pair_halves(n)) for n in names)
        if count >= (2 if cued else 3):
            found.extend((run.start(), name) for name in names)
    return found


def set_members(line: str, heading: str) -> list[tuple[int, str]]:
    """Return what a line lists after a heading that names a set.

    The whole text after the colon must be a list of at least three short
    parts, in any case of letters. A part in brackets is left out.

    Args:
        line: One line of a posting.
        heading: The name the model took from before the colon.
    """
    head, colon, rest = line.partition(":")
    head = head.strip()
    if not colon or _STUDY.search(line):
        return []
    if not head.casefold().endswith(heading.casefold()):
        return []
    if not _SET_WORD.search(heading) or _TRAIT_HEADING.search(heading):
        return []
    rest = re.sub(r"\([^()]*\)", "", rest).strip(" \t.;,")
    if re.search(r"[.!?]\s", rest):
        return []
    parts = [
        re.sub(r"^(?:and|or|ve|veya)\s+", "", p.strip())
        for p in re.split(r"[,;]", rest)
    ]
    if len(parts) < 3:
        return []
    if not all(1 <= len(p.split()) <= _MEMBER_WORDS for p in parts):
        return []
    return [(line.index(":") + 1, part) for part in parts]
