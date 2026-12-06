"""Find the names a posting lists in one line, for the extraction to add.

The model reads "Pandas, NumPy, SciPy, Scikit-Learn" or "(FastAPI,
Django/Flask, Pydantic)" and often keeps the first name or two. This module
reads such a list from the text itself: a run of names written with capital
letters and joined by commas, slashes or "and"/"or" ("ve"/"veya"). A run
inside brackets or after "such as", "e.g." or a colon is a list from two
names; anywhere else it takes three, so a phrase such as "Python and SQL" in
prose is left to the model.

What it does not do: it knows no skill. A name written in lower case
("transformers", "pgvector") is not found, a list of fields of study or
degrees is skipped on purpose (those are alternatives, not requirements),
and the importance of a name is not decided here: the caller gives it the
importance of the item the line belongs to.
"""

import re

_WORD = r"[A-Z0-9][\w+#\-]*(?:\.\w+)*"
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


def is_study(line: str) -> bool:
    """Tell whether a line speaks of a degree or a place of study."""
    return bool(_STUDY.search(line))


def listed_names(line: str) -> list[tuple[int, str]]:
    """Return the names a line lists with where each list starts, or none.

    Args:
        line: One line of a posting (a bullet or a paragraph).
    """
    if _STUDY.search(line):
        return []
    found: list[tuple[int, str]] = []
    for run in _RUN.finditer(line):
        names = [n.strip() for n in _SPLIT.split(run.group()) if n.strip()]
        if len(names) < 3 and not re.search(r"[,;]|\s\w+\s", run.group()):
            # "CAD/CAM": one name written with a slash, not a list.
            continue
        before = line[: run.start()]
        if _EXAMPLE.search(before):
            continue
        cued = bool(_CUE.search(before))
        if len(names) >= (2 if cued else 3):
            found.extend((run.start(), name) for name in names)
    return found
