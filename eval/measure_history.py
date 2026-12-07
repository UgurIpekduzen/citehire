"""Keep one line for every extraction measurement, to see a change over time.

A report on the screen says how the extraction does today. It cannot say
whether it does better than last month, and the answer to that is what a
change of the model, of a rule or of the look of postings moves. Each
measure (`run_extraction`, `posting_styles`, `posting_trends`) appends one
line to the git-ignored `data/measure-history.jsonl` when it ends: the
set, the numbers, the numbers of each group (a look, a layout, a posting)
and the commit it ran on.

What it does not keep: a posting's text, a skill name or a quote. The
real postings may not enter the repository, and a number about them does
not hold their words. It does not decide whether a change matters: the
model's own spread moves a result a little between two runs, so `compare`
calls a change under `NOISE` a spread, not a finding.
"""

import json
import statistics
import subprocess
from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import TYPE_CHECKING

# The measures import this module to write their line, so the outcome type
# is only named for the type checker, never imported at run time.
if TYPE_CHECKING:
    from eval.run_extraction import Outcome

ROOT = Path(__file__).resolve().parent.parent
HISTORY_PATH = ROOT / "data" / "measure-history.jsonl"

# A change in precision or recall under this is read as the spread of the
# model: the same code in two processes differs by up to about three names
# in a posting, which on a set of a few hundred expected items is about
# one or two points.
NOISE = 0.02


@dataclass(frozen=True)
class Group:
    """The numbers of one group (a look, a layout, a posting)."""

    name: str
    extractions: int
    precision: float
    recall: float


@dataclass(frozen=True)
class Record:
    """One finished measurement."""

    when: str
    set: str
    commit: str
    postings: int
    repeat: int
    precision: float
    recall: float
    importance: float
    years: float
    seconds: float
    groups: list[Group] = field(default_factory=list)


def ratio(part: int, whole: int) -> float:
    """Divide, with 0 for an empty whole."""
    return part / whole if whole else 0.0


def commit_now() -> str:
    """Return the short hash of the commit the code is on, or `unknown`."""
    try:
        done = subprocess.run(
            ["git", "rev-parse", "--short", "HEAD"],
            cwd=ROOT,
            capture_output=True,
            text=True,
            timeout=10,
            check=True,
        )
    except (OSError, subprocess.SubprocessError):
        return "unknown"
    return done.stdout.strip() or "unknown"


def group_of(name: str, rows: "list[Outcome]") -> Group:
    """Return the precision and recall of the outcomes of one group."""
    tp = sum(o.matched for o in rows)
    return Group(
        name,
        len(rows),
        ratio(tp, sum(o.predicted for o in rows)),
        ratio(tp, sum(o.expected for o in rows)),
    )


def summarize(
    set_name: str,
    named: "list[tuple[str, Outcome]]",
    repeat: int,
    commit: str | None = None,
    now: datetime | None = None,
) -> Record:
    """Turn the outcomes of a run, each with its group name, into a record.

    Args:
        set_name: the measured set (`dev`, `real`, `layouts`, `trends`).
        named: each outcome with the name of its group.
        repeat: how many times each posting was extracted.
        commit: the commit to write; read from git when left out.
        now: the time to write; the clock when left out.
    """
    outcomes = [o for _, o in named]
    tp = sum(o.matched for o in outcomes)
    names = list(dict.fromkeys(name for name, _ in named))
    stamp = (now or datetime.now(UTC)).replace(microsecond=0).isoformat()
    return Record(
        when=stamp,
        set=set_name,
        commit=commit or commit_now(),
        postings=len({o.posting_id for o in outcomes}),
        repeat=repeat,
        precision=ratio(tp, sum(o.predicted for o in outcomes)),
        recall=ratio(tp, sum(o.expected for o in outcomes)),
        importance=ratio(sum(o.importance_right for o in outcomes), tp),
        years=ratio(sum(o.years_right for o in outcomes), tp),
        seconds=statistics.mean(o.seconds for o in outcomes),
        groups=[group_of(n, [o for m, o in named if m == n]) for n in names],
    )


def append(record: Record, path: Path = HISTORY_PATH) -> None:
    """Add a record as one line, making the folder when needed."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as out:
        out.write(json.dumps(asdict(record)) + "\n")


def load(path: Path = HISTORY_PATH) -> list[Record]:
    """Read every record, oldest first; a line that does not parse is skipped.

    A half-written last line (a run stopped while writing) must not hide
    the lines before it.
    """
    if not path.exists():
        return []
    records = []
    for line in path.read_text(encoding="utf-8").splitlines():
        try:
            data = json.loads(line)
            data["groups"] = [Group(**g) for g in data.get("groups", [])]
            records.append(Record(**data))
        except (json.JSONDecodeError, TypeError):
            continue
    return records


def sets(records: list[Record]) -> list[str]:
    """Return the names of the sets in the order they first appear."""
    return list(dict.fromkeys(r.set for r in records))


def last_two(
    records: list[Record], set_name: str
) -> tuple[Record | None, Record | None]:
    """Return the run before the last and the last run of a set."""
    rows = [r for r in records if r.set == set_name]
    if not rows:
        return None, None
    return (rows[-2] if len(rows) > 1 else None), rows[-1]


def change(before: float, after: float) -> str:
    """Name a move: `same`, `spread` (under `NOISE`), `up` or `down`."""
    delta = after - before
    if delta == 0:
        return "same"
    if abs(delta) < NOISE:
        return "spread"
    return "up" if delta > 0 else "down"


def compare(before: Record, after: Record) -> list[str]:
    """Write the lines that tell what moved between two runs of a set.

    Each group is named only when its precision or recall moved more than
    the spread; a group that is in one run only is named as new or gone.
    """
    lines = [
        f"precision {before.precision:.3f} to {after.precision:.3f} "
        f"({change(before.precision, after.precision)}), "
        f"recall {before.recall:.3f} to {after.recall:.3f} "
        f"({change(before.recall, after.recall)})"
    ]
    old = {g.name: g for g in before.groups}
    new = {g.name: g for g in after.groups}
    for name, group in new.items():
        if name not in old:
            lines.append(f"{name}: new")
            continue
        for label, was, now in (
            ("precision", old[name].precision, group.precision),
            ("recall", old[name].recall, group.recall),
        ):
            if change(was, now) in ("up", "down"):
                lines.append(f"{name} {label} {was:.3f} to {now:.3f}")
    lines += [f"{name}: gone" for name in old if name not in new]
    return lines
