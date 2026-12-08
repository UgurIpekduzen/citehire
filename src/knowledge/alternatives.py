"""Find the requirements a posting offers as alternatives, "A, B or C".

One of a group is enough, so the score counts a group once (`ranking`). The
group is read from the posting's own line and not from the model: two items
stand together when only a comma or an "or" ("veya", "ya da") is between
their names, and at least one of those is an "or". Both readers, the local
and the cloud model, are treated alike.

What it does not do: judge anything, or find alternatives written another
way. A slash ("Django/Flask"), "either" with words between, "one of the
following" over a list and an "or" between phrases the items do not name
whole ("LLM or RAG deployment") stay separate requirements, which is the
reading from before. Items of different importance are not grouped.
"""

import re

# What may stand between two alternatives: a Turkish case suffix of the name
# before, a comma, and the word of choice.
_GAP = re.compile(
    r"(?:['’]\w+)?\s*(?P<comma>,)?\s*"
    r"(?P<choice>and/or\s|ve/veya\s|or\s|veya\s|ya da\s|yada\s)?\s*",
    re.IGNORECASE,
)
# Marks of bold and code that may surround a name.
_MARKS = re.compile(r"[*`_]")


def _flat(text: str) -> str:
    return " ".join(_MARKS.sub("", text).split())


def _places(line: str, items: list) -> list[tuple[int, int, int]]:
    """Where the names of the items stated by this line stand in it."""
    found = []
    folded = line.casefold()
    for index, item in enumerate(items):
        # An item belongs to the line its quote is from: a skill demanded by
        # itself elsewhere stays demanded.
        if _flat(item.quote).casefold().strip(" -.•#") not in folded:
            continue
        name = re.escape(_flat(item.skill))
        match = re.search(rf"(?<![\w+#]){name}(?![\w+#])", line, re.IGNORECASE)
        if match:
            found.append((match.start(), match.end(), index))
    return sorted(found)


def _chains(line: str, items: list) -> list[list[int]]:
    """The runs of items a line offers as alternatives."""
    chains: list[list[int]] = []
    run: list[int] = []
    chosen = False
    end = 0
    for start, stop, index in _places(line, items):
        gap = _GAP.fullmatch(line[end:start]) if run else None
        joined = (
            gap is not None
            and bool(gap["comma"] or gap["choice"])
            # "Django or Flask, Pydantic": a comma after the choice has been
            # made goes on to another thing.
            and not (chosen and not gap["choice"])
            and items[index].importance == items[run[-1]].importance
        )
        if not joined:
            if chosen and len(run) > 1:
                chains.append(run)
            run, chosen = [], False
        run.append(index)
        chosen = chosen or (joined and bool(gap["choice"]))
        end = stop
    if chosen and len(run) > 1:
        chains.append(run)
    return chains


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
