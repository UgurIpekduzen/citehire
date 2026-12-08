"""Keep one line for every run of the ranking and fairness measures.

Like `eval/measure_history.py` for the extraction, for the two measures of
what happens after it: how well a pool is ranked (`run_matching`) and
whether a protected line changes anything (`fairness`). Each appends one
line of numbers to the git-ignored `data/check-history.jsonl` when a full
run ends: the check, the commit and the numbers, which the System page
shows next to the run before.

What it does not keep: a CV, a posting or a name. It judges nothing.
"""

import json
from datetime import UTC, datetime
from pathlib import Path

from eval import measure_history

HISTORY_PATH = measure_history.ROOT / "data" / "check-history.jsonl"


def append(
    check: str,
    numbers: dict[str, float],
    seconds: float,
    path: Path = HISTORY_PATH,
    commit: str | None = None,
    now: datetime | None = None,
) -> None:
    """Add one finished run as one line, making the folder when needed."""
    stamp = (now or datetime.now(UTC)).replace(microsecond=0).isoformat()
    line = {
        "when": stamp,
        "check": check,
        "commit": commit or measure_history.commit_now(),
        "seconds": round(seconds, 1),
        "numbers": numbers,
    }
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as out:
        out.write(json.dumps(line) + "\n")
