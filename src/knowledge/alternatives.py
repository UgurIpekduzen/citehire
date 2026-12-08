"""Find the requirements a posting offers as alternatives, "A, B or C".

One of a group is enough, so the score counts a group once (`ranking`). The
group is read from the posting's own line and not from the model: two items
stand together when only a comma or an "or" ("veya", "ya da", "or other") is
between their names, and at least one of those is an "or". A list that ends
in "or a related field" or ", or similar" is a choice too. Both readers, the
local and the cloud model, are treated alike.

What it does not do: judge anything, or find alternatives written another
way. A slash ("Django/Flask"), "either" with words between, "one of the
following" over a list and an "or" between phrases the items do not name
whole ("LLM or RAG deployment") stay separate requirements, which is the
reading from before. Items of different importance are not grouped.
"""

import re

# What may stand between two alternatives: a Turkish case suffix of the name
# before, a comma, and the word of choice ("Git or other version control").
_GAP = re.compile(
    r"(?:['’]\w+)?\s*(?P<comma>,)?\s*"
    r"(?P<choice>(?:and/or|ve/veya|or|veya|ya da|yada)\s"
    r"(?:(?:other|another|başka bir|diğer)\s)?)?\s*",
    re.IGNORECASE,
)
# What may close a list without naming one more thing and still make it a
# choice: "or a related field" after degrees and roles. "or similar" needs
# the comma before it, which gives it to the whole list: in "Python, Git or
# similar" it may belong to Git alone.
_TAIL = re.compile(
    r"(?:['’]\w+)?\s*(?:"
    r",?\s*(?:or|veya|ya da)\s+(?:(?:a|an|any|another)\s+)?"
    r"(?:(?:closely\s+)?(?:related|relevant)\s+"
    r"(?:technical\s+)?(?:field|discipline|role|area|subject|degree)|"
    r"ilgili\s+(?:bir\s+)?(?:bölüm|alan))"
    r"|,\s*(?:or|veya|ya da)\s+(?:similar|equivalent|comparable|benzer\w*)"
    r")",
    re.IGNORECASE,
)
# Marks of bold and code that may surround a name.
_MARKS = re.compile(r"[*`_]")


def _flat(text: str) -> str:
    return " ".join(_MARKS.sub("", text).split())


def _places(line: str, items: list) -> list[tuple[int, int, int, bool]]:
    """Where the names of the items stand in a line, in their order.

    The last value says whether this line states the item: only such an item
    joins a group, another one only keeps the list from breaking ("Computer
    Science, Data Science, Mathematics" with Data Science read from the line
    of experience).
    """
    found = []
    folded = line.casefold()
    for index, item in enumerate(items):
        # An item belongs to the line its quote is from: a skill demanded by
        # itself elsewhere stays demanded.
        stated = _flat(item.quote).casefold().strip(" -.•#") in folded
        name = re.escape(_flat(item.skill))
        match = re.search(rf"(?<![\w+#]){name}(?![\w+#])", line, re.IGNORECASE)
        if match:
            found.append((match.start(), match.end(), index, stated))
    # One name to a place: the item this line states, else the longer name.
    kept: list[tuple[int, int, int, bool]] = []
    for place in sorted(found, key=lambda p: (not p[3], p[0] - p[1], p[0])):
        if all(place[1] <= k[0] or place[0] >= k[1] for k in kept):
            kept.append(place)
    return sorted(kept)


def _chains(line: str, items: list) -> list[list[int]]:
    """The runs of items a line offers as alternatives."""
    chains: list[list[int]] = []
    run: list[int] = []
    chosen = False
    # The end of the last name of the list being read, or none outside one.
    end: int | None = None
    for start, stop, index, stated in _places(line, items):
        gap = None if end is None else _GAP.fullmatch(line[end:start])
        joined = (
            gap is not None
            and bool(gap["comma"] or gap["choice"])
            # "Django or Flask, Pydantic": a comma after the choice has been
            # made goes on to another thing.
            and not (chosen and not gap["choice"])
            and (
                not run or items[index].importance == items[run[-1]].importance
            )
        )
        if not joined:
            chains.append(run if chosen or _closed(line, end) else [])
            run, chosen = [], False
        if stated:
            run.append(index)
        chosen = chosen or (joined and bool(gap["choice"]))
        end = stop
    chains.append(run if chosen or _closed(line, end) else [])
    return [chain for chain in chains if len(chain) > 1]


def _closed(line: str, end: int | None) -> bool:
    """Tell whether a list that ends here is closed as a choice."""
    return end is not None and bool(_TAIL.match(line, end))


def grouped(posting: str, items: list) -> list:
    """Return the items with a shared `group` on each set of alternatives.

    Args:
        posting: The posting text the items were read from.
        items: The requirements; what group they carried is not kept.

    Returns:
        The items in the same order; one outside any set has no group.
    """
    groups: dict[int, str] = {}
    number = 0
    for line in posting.splitlines():
        for chain in _chains(_flat(line), items):
            # A posting may say a sentence twice; the items keep their group.
            if any(index in groups for index in chain):
                continue
            number += 1
            groups.update(dict.fromkeys(chain, f"alt-{number}"))
    return [
        item.model_copy(update={"group": groups.get(index)})
        for index, item in enumerate(items)
    ]
