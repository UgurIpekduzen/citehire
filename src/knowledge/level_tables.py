"""Read the importance of the rows of a table of skills from the posting.

A table of "skill, level, years" says which rows are required in a sentence
next to it ("Basic and Good are required; Expert is preferred"). The model
reads such a legend the wrong way round now and then: on one Turkish posting
four of five rows came out reversed (2026-12-07). The legend is a plain rule,
so it is applied in code.

A row gets an importance when a cell of it is only a strength word
("Required", "Nice to have", "Zorunlu"), or when a column holds levels and
the text outside the table names every level of that column as required or as
preferred, none as both. A legend that is partial, negated or in two minds
is not used, and the model's answer stays.

What it does not do: read a table that is not written with "|" marks, a
legend that speaks of levels without naming them ("Basic and above"), or a
grid of ticks.
"""

import re

_REQUIRED = re.compile(r"required|must|essential|mandatory|şart|zorunlu")
_PREFERRED = re.compile(r"preferred|nice to have|a plus|bonus|optional|tercih")
# A cell that is a strength word and nothing more: "Bonus calculation" in the
# column of skills must not count.
_REQUIRED_CELL = re.compile(
    r"required|must(?:[- ]have)?|mandatory|essential|zorunlu|şart"
)
_PREFERRED_CELL = re.compile(
    r"preferred|nice[- ]to[- ]have|a plus|bonus|optional|"
    r"tercih(?:en| sebebi)?|artı"
)
# "Expert is not required" says the opposite of its cue word.
_NEGATION = re.compile(r"\bnot\b|n't\b|\bno\b|değil")
_DIVIDER = re.compile(r"[\s|:\-]+")


def lowered(text: str) -> str:
    """Lower a text, keeping the Turkish dotted capital a plain "i"."""
    return text.replace("İ", "i").casefold()


def cells_of(line: str) -> list[str]:
    """Return the lowered cells of a table line, without bold marks."""
    return [
        lowered(cell.strip().strip("*").strip())
        for cell in line.strip().strip("|").split("|")
    ]


def tables(lines: list[str]) -> list[list[str]]:
    """Return the body rows of each table written with "|" marks."""
    found, block = [], []
    for line in [*lines, ""]:
        if line.strip().startswith("|"):
            block.append(line)
            continue
        # A heading row, a divider and at least one row make a table.
        if len(block) > 2 and _DIVIDER.fullmatch(block[1]):
            found.append(block[2:])
        block = []
    return found


def named(level: str, clause: str) -> bool:
    """Tell whether a clause names a level as a whole word."""
    return bool(re.search(rf"(?<!\w){re.escape(level)}(?!\w)", clause))


def legend(levels: set[str], clauses: list[str]) -> dict[str, str]:
    """Return the importance of each level, or nothing unless all are told."""
    told: dict[str, set[str]] = {level: set() for level in levels}
    for clause in clauses:
        required = bool(_REQUIRED.search(clause))
        preferred = bool(_PREFERRED.search(clause))
        if not (required or preferred):
            continue
        for level in levels:
            if not named(level, clause):
                continue
            if required and preferred or _NEGATION.search(clause):
                told[level].add("unclear")
            else:
                told[level].add("required" if required else "preferred")
    if all(v in ({"required"}, {"preferred"}) for v in told.values()):
        return {level: next(iter(v)) for level, v in told.items()}
    return {}


def strength(cell: str) -> str:
    """Return the importance a cell states on its own, or an empty string."""
    if _REQUIRED_CELL.fullmatch(cell):
        return "required"
    if _PREFERRED_CELL.fullmatch(cell):
        return "preferred"
    return ""


def row_importance(posting: str) -> dict[str, str]:
    """Return the importance of each table row the posting makes clear.

    Returns:
        The importance (`required` or `preferred`) keyed by the whole line.
    """
    lines = posting.splitlines()
    outside = "\n".join(x for x in lines if not x.strip().startswith("|"))
    clauses = re.split(r"[.;!?]\s|[;\n]", lowered(outside))
    found: dict[str, str] = {}
    for rows in tables(lines):
        cells = [cells_of(row) for row in rows]
        width = min(len(c) for c in cells)
        # The first column names the skill, so it is never the level.
        for column in range(1, width):
            values = {c[column] for c in cells}
            told = {v: strength(v) for v in values}
            if not all(told.values()):
                told = legend(values, clauses)
            if told:
                found.update(
                    (row, told[c[column]])
                    for row, c in zip(rows, cells, strict=True)
                )
                break
    return found
