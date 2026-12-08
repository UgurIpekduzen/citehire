"""Count how the postings people upload are read, in numbers only.

The measures of `eval/` compare a reading with a list written in advance,
so they say nothing about a posting nobody has labelled. These numbers do,
a little: a reading that suddenly keeps few items, drops many, returns
sentences for names or finds nothing preferred, or a list a person has to
correct heavily before confirming it, points at a kind of posting the
extraction does not handle.

What it does not do: keep a posting's text, a skill's name or a quote, say
which items were wrong, or judge the reading itself. A person's renaming of
an item counts as one removed and one added. Only the first confirmation of
a posting is counted: later edits compare a list with the person's own.
"""

from collections.abc import Sequence

import config
from src.knowledge import job_posting

READERS = ("local", "cloud")
# Every count a posting's row holds, in the order of the table's columns.
READING = (
    "items",
    "dropped",
    "excluded",
    "long_names",
    "preferred",
    "groups",
)
REVIEW = (
    "removed",
    "added",
    "importance_changed",
    "years_changed",
    "ungrouped",
)


def of_reading(extraction: job_posting.Extraction) -> dict[str, int]:
    """Count what a reading of one posting gave."""
    items = extraction.requirements
    return {
        "items": len(items),
        "dropped": len(extraction.dropped),
        "excluded": len(extraction.excluded),
        "long_names": sum(
            len(i.skill.split()) > config.SIGNAL_LONG_WORDS for i in items
        ),
        "preferred": sum(i.importance == "preferred" for i in items),
        "groups": len({i.group for i in items if i.group}),
    }


def corrections(
    read: Sequence[job_posting.Requirement],
    confirmed: Sequence[job_posting.Requirement],
) -> dict[str, int]:
    """Count what a person changed in a list before confirming it."""
    before = {i.skill.strip().casefold(): i for i in read}
    after = {i.skill.strip().casefold(): i for i in confirmed}
    kept = before.keys() & after.keys()
    # Removing one of two alternatives leaves the other with no group; that
    # is the removal and not a second correction.
    broken = {item.group for k, item in before.items() if k not in kept}
    return {
        "removed": len(before.keys() - after.keys()),
        "added": len(after.keys() - before.keys()),
        "importance_changed": sum(
            before[k].importance != after[k].importance for k in kept
        ),
        "years_changed": sum(
            before[k].min_years != after[k].min_years for k in kept
        ),
        "ungrouped": sum(
            bool(before[k].group)
            and before[k].group not in broken
            and not after[k].group
            for k in kept
        ),
    }


def _reader(name: str, rows: list[dict]) -> dict:
    reviewed = [r for r in rows if r["reviewed"]]
    return {
        "read_by": name,
        "postings": len(rows),
        **{key: sum(r[key] for r in rows) for key in READING},
        "empty": sum(r["items"] == 0 for r in rows),
        "no_preferred": sum(r["preferred"] == 0 for r in rows),
        "reviewed": len(reviewed),
        # Confirmed exactly as read.
        "untouched": sum(not any(r[k] for k in REVIEW) for r in reviewed),
        **{key: sum(r[key] for r in reviewed) for key in REVIEW},
    }


def summary(rows: list[dict]) -> dict:
    """Add the rows up for each reader and count why the cloud was skipped.

    Args:
        rows: One dictionary for each posting, as the repository returns
            them.

    Returns:
        The number of postings, a total for each reader that read one and,
        for each reason, how often a posting meant for the cloud was read
        locally.
    """
    skipped: dict[str, int] = {}
    for row in rows:
        if row["skipped"]:
            skipped[row["skipped"]] = skipped.get(row["skipped"], 0) + 1
    return {
        "postings": len(rows),
        "readers": [
            _reader(name, mine)
            for name in READERS
            if (mine := [r for r in rows if r["read_by"] == name])
        ],
        "skipped": skipped,
    }
