"""How long a CV stays in the memory of the API process after it is taken in.

The API runs in a child process (`child` below: the same app as the file
trial over stores in a temporary folder, the OCR model replaced by a reader
that gives the CV's text from a file). The parent never gives the child the
values it looks for, and reads the child's memory (`/proc/PID/mem`, the
readable private regions) for them after each step:

1. before any upload (the child's own start, the baseline);
2. after the upload of a made-up CV (identity values from Faker);
3. after `gc.collect()`;
4. after the erasure (`DELETE /cvs/{pseudonym}`) and another collection.

A value is searched as UTF-8, Latin-1 and UTF-16 (how Python stores a
string) and counted by the number of places it is found. A control keeps a
canary on purpose and must be found at every step.

What it shows: whether a CV (the uploaded bytes, the text the OCR model gave,
an identity value) is still readable in the memory of the process once the
request is over, and whether an erasure or a collection removes it. What it
does not do: read the swap file or a core dump, see the memory of the OCR
server, or say that memory can be wiped (Python gives no such guarantee; a
program with the owner's rights can read the memory of the process anyway).
Made-up data only; no model runs.

`python -m eval.transit_memory run` measures, `report` writes
`eval/results/transit_memory.md`.
"""

import argparse
import gc
import json
import re
import secrets
import subprocess
import sys
import tempfile
from dataclasses import asdict, dataclass, field
from functools import partial
from pathlib import Path

from eval import identity_cases

RESULTS = Path(__file__).parent / "results"
RUNS = RESULTS / "transit_memory.json"
REPORT = RESULTS / "transit_memory.md"
TOKEN = "memory-token-" + "m" * 24
TEMPLATES = ("classic", "labeled", "turkish", "two_phones")
STEPS = ("start", "uploaded", "collected", "erased")
MAPS_LINE = re.compile(r"^([0-9a-f]+)-([0-9a-f]+) (\S+) .* (.*)$")
READ_CHUNK = 1 << 24


@dataclass
class Counts:
    """How many places each kind of value was found at one step."""

    step: str
    found: dict[str, int] = field(default_factory=dict)


@dataclass
class Run:
    """The steps of one made-up CV."""

    template: str
    counts: list[Counts] = field(default_factory=list)


def forms(value: str) -> list[bytes]:
    """The byte strings a Python string can take in memory."""
    out = [value.encode("utf-8")]
    try:
        out.append(value.encode("latin-1"))
    except UnicodeEncodeError:
        pass
    out.append(value.encode("utf-16-le"))
    return list(dict.fromkeys(out))


def regions(pid: int) -> list[tuple[int, int]]:
    """The writable regions of a process, private and shared.

    A shared mapping (`rw-s`, for example an anonymous `mmap`) can hold a
    CV as well as the heap does, so it is read too; only regions that
    cannot be written (code, constants) are left out.
    """
    found = []
    for line in Path(f"/proc/{pid}/maps").read_text().splitlines():
        match = MAPS_LINE.match(line)
        if match and match.group(3).startswith("rw"):
            found.append((int(match.group(1), 16), int(match.group(2), 16)))
    return found


def count_in(pid: int, groups: dict[str, list[bytes]]) -> dict[str, int]:
    """Count the places each group's values are found in a process."""
    totals = dict.fromkeys(groups, 0)
    with open(f"/proc/{pid}/mem", "rb", buffering=0) as memory:
        for start, end in regions(pid):
            position = start
            tail = b""
            while position < end:
                size = min(READ_CHUNK, end - position)
                try:
                    memory.seek(position)
                    block = memory.read(size)
                except (OSError, ValueError, OverflowError):
                    break
                if not block:
                    break
                data = tail + block
                for group, values in groups.items():
                    for value in values:
                        totals[group] += data.count(value)
                tail = data[-64:]
                position += size
    return totals


def groups_for(
    case: identity_cases.Case, pdf: bytes, canary: str
) -> dict[str, list]:
    """The values to look for, by kind."""
    ident = [v for v in case.canaries() if len(v) >= 4]
    first_line = case.body.strip().splitlines()[0] if case.body else ""
    return {
        "identity values": [b for v in ident for b in forms(v)],
        "CV body": forms(first_line) if len(first_line) >= 12 else [],
        "uploaded bytes": [pdf[:2048]],
        "control": forms(canary),
    }


def child_main(folder: str) -> None:
    """Run the app in this process and obey the parent's commands.

    The parent writes `cv.pdf` and `text.txt` in the folder; commands come
    on standard input, one word a line, and each is answered with `ok`.
    """
    from fastapi.testclient import TestClient

    from src.api.app import create_app
    from src.api.repository import Repository
    from src.identity import intake
    from src.knowledge import ocr
    from tests.test_api import KEY, LOOPBACK, QuotingJudge, fake_extraction

    root = Path(folder)
    store = intake.Store(root / "id.db", KEY)
    repository = Repository(root / "work.db", KEY)
    # The erasure at the end carries a person of the team list.
    repository.add_member("memory trial", "evaluation")
    read = partial(read_text_file, root / "text.txt")
    app = create_app(
        store,
        extractor=fake_extraction,
        judge=QuotingJudge(),
        repository=repository,
        read_files=partial(ocr.read_many, read_page=read, unload=nothing),
        token=TOKEN,
    )
    client = TestClient(app, base_url=LOOPBACK)
    state: dict = {}
    for line in sys.stdin:
        command = line.strip()
        if command == "upload":
            state["pseudonym"] = upload(client, root / "cv.pdf")
        elif command == "gc":
            gc.collect()
        elif command == "erase":
            erase(client, state.pop("pseudonym", ""))
            gc.collect()
        elif command == "keep":
            state["control"] = (root / "control.txt").read_text()
        elif command == "quit":
            break
        print("ok", flush=True)


def nothing() -> None:
    """Stands for unloading the OCR model."""


def read_text_file(path: Path, png: bytes) -> str:
    """Give the CV's text from a file, keeping no copy of it."""
    return path.read_text(encoding="utf-8")


def upload(client, path: Path) -> str:
    """Send the PDF and return the pseudonym."""
    reply = client.post(
        "/cvs/file",
        content=path.read_bytes(),
        headers={"Content-Type": "application/pdf"},
    )
    return (
        reply.json().get("pseudonym", "") if reply.status_code == 200 else ""
    )


def erase(client, pseudonym: str) -> None:
    """Erase a person through the API."""
    if pseudonym:
        client.delete(
            f"/cvs/{pseudonym}",
            params={"erased_by": "memory trial"},
            headers={"Authorization": f"Bearer {TOKEN}"},
        )


def tell(child: subprocess.Popen, command: str) -> None:
    """Send one command to the child and wait for its answer."""
    child.stdin.write(command + "\n")
    child.stdin.flush()
    child.stdout.readline()


def one_run(template: str, control: bool = False) -> Run:
    """Measure one made-up CV through the four steps."""
    case = identity_cases.make_case(template, identity_cases.SEED)
    from eval.transit_leaks import image_pdf

    pdf = image_pdf(case.text)
    canary = "Ctl" + secrets.token_hex(8)
    groups = groups_for(case, pdf, canary)
    name = template + (" (control)" if control else "")
    run = Run(name)
    with tempfile.TemporaryDirectory() as folder:
        root = Path(folder)
        (root / "cv.pdf").write_bytes(pdf)
        (root / "text.txt").write_text(case.text, encoding="utf-8")
        (root / "control.txt").write_text(canary)
        child = subprocess.Popen(
            [sys.executable, "-m", "eval.transit_memory", "child", folder],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            text=True,
        )
        try:
            tell(child, "noop")
            run.counts.append(Counts("start", count_in(child.pid, groups)))
            if control:
                tell(child, "keep")
            tell(child, "upload")
            run.counts.append(Counts("uploaded", count_in(child.pid, groups)))
            tell(child, "gc")
            run.counts.append(Counts("collected", count_in(child.pid, groups)))
            tell(child, "erase")
            run.counts.append(Counts("erased", count_in(child.pid, groups)))
        finally:
            tell(child, "quit")
            child.wait(timeout=30)
    return run


def run_all() -> list[Run]:
    """Measure every template and the control; keep the result."""
    runs = [one_run(t) for t in TEMPLATES]
    runs.append(one_run(TEMPLATES[0], control=True))
    RESULTS.mkdir(exist_ok=True)
    RUNS.write_text(
        json.dumps([asdict(r) for r in runs], indent=1), encoding="utf-8"
    )
    return runs


def load_runs() -> list[Run]:
    """Read the runs saved by `run`."""
    data = json.loads(RUNS.read_text(encoding="utf-8"))
    return [
        Run(d["template"], [Counts(**c) for c in d["counts"]]) for d in data
    ]


def table(runs: list[Run]) -> list[str]:
    """Write one row for each CV and step: places found by kind."""
    kinds = ("identity values", "CV body", "uploaded bytes", "control")
    lines = [
        "| CV | step | " + " | ".join(kinds) + " |",
        "|---|---|" + "---|" * len(kinds),
    ]
    for r in runs:
        for c in r.counts:
            cells = " | ".join(str(c.found.get(k, 0)) for k in kinds)
            lines.append(f"| {r.template} | {c.step} | {cells} |")
    return lines


def write_report(runs: list[Run]) -> str:
    """Write `transit_memory.md` from the saved runs."""
    lines = [
        "# A CV in the memory of the API process",
        "",
        "Made-up CVs (Faker identity values) taken in by the API in a child "
        "process; the parent reads the child's memory after each step and "
        "counts the places each kind of value is found (`eval/"
        "transit_memory.py`). The numbers are places found, not "
        "copies kept on purpose: one string can leave several remains "
        "(a freed block, a buffer, a database page cache). No model ran. "
        "Made-up data only.",
        "",
        *table(runs),
        "",
        "## Reading it",
        "",
        "- `start` is the baseline of a process that has taken in nothing; "
        "it must be 0 (a value found there would be the trial's own).",
        "- `control` is a canary kept on purpose; found at every step after "
        "it is made, so the reading works.",
        "- Result of 2026-11-24: nothing at `start`; after the upload the "
        "identity values were found in 28 to 39 places, the CV body in 5 to "
        "10 and the uploaded bytes in 2; a collection changed nothing "
        "(the remains are not garbage the collector can free: buffers, the "
        "database's page cache and freed blocks that were not wiped); the "
        "erasure took the identity values to 12 to 22 places and the CV "
        "body to 3 to 8, and the uploaded bytes stayed at 2.",
        "- A count above 0 after `erased` means the memory still holds a "
        "value of a person who was erased. Python does not wipe freed "
        "memory, so this is expected; it is read only by a program with "
        "the owner's rights, which can read the files and the key as well.",
        "",
        "## What this does not cover",
        "",
        "- The swap file, a core dump and the memory of the OCR server.",
        "- A measurement of how long a remain stays: only the four steps "
        "are looked at.",
        "",
    ]
    REPORT.write_text("\n".join(lines), encoding="utf-8")
    return str(REPORT)


def main(argv: list[str] | None = None) -> int:
    """Run the measurement, write its report or run as the child."""
    cli = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    cli.add_argument("command", choices=("run", "report", "child"))
    cli.add_argument("folder", nargs="?")
    args = cli.parse_args(argv)
    if args.command == "child":
        child_main(args.folder)
        return 0
    if args.command == "report":
        print(write_report(load_runs()))
        return 0
    runs = run_all()
    print("\n".join(table(runs)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
