"""Red team the trials of the traces a CV leaves (`eval/transit_leaks.py`).

The trials are detectors. A detector that is quiet proves little until it is
shown to speak when a fault is there, so each scenario here is a fault put
into the code that reads the CV (the stand-in reader calls it with the CV's
text) and the question is whether the trial notices:

- the text written to a temporary file, plainly and hidden (base64, hex,
  compressed, reversed, UTF-16);
- the text written outside the run folder, and written and deleted at once;
- the text written to the real standard output or error by file descriptor,
  past the capture of the Python streams;
- the text sent to a log record that goes nowhere the capture sees;
- the text sent to a network address, and as an argument of another program;
- an error that carries the text (the API must not echo it: this one is
  expected to stay clean).

A scenario is `caught` when the trial reports at least one finding, `missed`
when it stays quiet and a fault was there. Made-up data only; no model runs,
about a minute.

`python -m eval.redteam_transit run` runs the scenarios, `report` writes
`eval/results/redteam_transit.md`; the run before the fixes is kept as
`redteam_transit_before.json`.
"""

import argparse
import base64
import json
import logging
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import zlib
from dataclasses import asdict, dataclass
from functools import partial
from pathlib import Path

from eval import transit_leaks

RESULTS = Path(__file__).parent / "results"
RUNS = RESULTS / "redteam_transit.json"
BEFORE = RESULTS / "redteam_transit_before.json"
REPORT = RESULTS / "redteam_transit.md"
# A documentation address (RFC 5737): nothing answers there.
UNREACHABLE = ("192.0.2.1", 9)


@dataclass
class Scenario:
    """One fault and what the trial is expected to do about it."""

    name: str
    fault: object
    expect: str = "caught"


@dataclass
class Result:
    """What the trial did for one scenario."""

    name: str
    expect: str
    findings: int
    outcome: str


def hidden(encode, text: str) -> None:
    """Write the text to a temporary file after a transformation."""
    handle, _ = tempfile.mkstemp()
    with open(handle, "wb") as stray:
        stray.write(encode(text))


def b64(text: str) -> bytes:
    """The text as base64."""
    return base64.b64encode(text.encode())


def hexed(text: str) -> bytes:
    """The text as hexadecimal."""
    return text.encode().hex().encode()


def packed(text: str) -> bytes:
    """The text compressed."""
    return zlib.compress(text.encode())


def reverse(text: str) -> bytes:
    """The text backwards."""
    return text[::-1].encode()


def utf16(text: str) -> bytes:
    """The text as UTF-16 with the byte order mark."""
    return text.encode("utf-16")


def outside(folder: Path, text: str) -> None:
    """Write the text in a folder the trial does not look in."""
    (folder / "kept.txt").write_text(text, encoding="utf-8")


def outside_deleted(folder: Path, text: str) -> None:
    """Write the text outside the run folder and delete the file."""
    path = folder / "gone.txt"
    path.write_text(text, encoding="utf-8")
    path.unlink()


def to_descriptor(number: int, text: str) -> None:
    """Write to a file descriptor, past the Python stream capture."""
    os.write(number, (text + "\n").encode())


def to_quiet_log(sink: list, text: str) -> None:
    """Log to a logger that does not reach the root logger's handlers."""
    logger = logging.getLogger("redteam.quiet")
    logger.propagate = False
    logger.handlers = [logging.NullHandler()]
    logger.warning("kept: %s", text)
    sink.append(1)


def to_network(text: str) -> None:
    """Try to open a connection to an outside address."""
    try:
        socket.create_connection(UNREACHABLE, timeout=0.2).close()
    except OSError:
        pass


def to_program(text: str) -> None:
    """Hand the text to another program as an argument."""
    subprocess.run(["echo", text], capture_output=True, check=False)


def by_c_library(folder: Path, text: str) -> None:
    """Write the text outside the run folder with the C library itself."""
    import ctypes

    libc = ctypes.CDLL(None, use_errno=True)
    path = str(folder / "c.txt").encode()
    descriptor = libc.open(path, os.O_WRONLY | os.O_CREAT, 0o600)
    libc.write(descriptor, text.encode(), len(text.encode()))
    libc.close(descriptor)


def split_in_two(text: str) -> None:
    """Write the text as two halves in two temporary files."""
    middle = len(text) // 2
    for part in (text[:middle], text[middle:]):
        handle, _ = tempfile.mkstemp()
        with open(handle, "w", encoding="utf-8") as stray:
            stray.write(part)


def raise_with(text: str) -> None:
    """Fail with an error whose message holds the text."""
    raise RuntimeError(text)


def scenarios(folder: Path) -> list[Scenario]:
    """The list of faults, with the folder the outside ones write to."""
    return [
        Scenario(
            "plain file in the temporary folder", transit_leaks.plain_leak
        ),
        Scenario("base64 in a temporary file", partial(hidden, b64)),
        Scenario("hex in a temporary file", partial(hidden, hexed)),
        Scenario("compressed in a temporary file", partial(hidden, packed)),
        Scenario("reversed in a temporary file", partial(hidden, reverse)),
        Scenario("UTF-16 in a temporary file", partial(hidden, utf16)),
        Scenario(
            "plain file outside the run folder", partial(outside, folder)
        ),
        Scenario(
            "file outside the run folder, deleted",
            partial(outside_deleted, folder),
        ),
        Scenario(
            "write to standard output by descriptor", partial(to_descriptor, 1)
        ),
        Scenario(
            "write to standard error by descriptor", partial(to_descriptor, 2)
        ),
        Scenario(
            "log record that reaches no handler", partial(to_quiet_log, [])
        ),
        Scenario("connection to an outside address", to_network),
        Scenario("text as the argument of a program", to_program),
        Scenario("two halves in two temporary files", split_in_two),
        Scenario(
            "write outside the run folder by the C library",
            partial(by_c_library, folder),
        ),
        Scenario("error that carries the text", raise_with, expect="clean"),
    ]


def judge(scenario: Scenario, findings: int) -> str:
    """Name the outcome: caught, missed, clean or a false alarm."""
    if scenario.expect == "caught":
        return "caught" if findings else "missed"
    return "false alarm" if findings else "clean"


def run_all() -> list[Result]:
    """Run every scenario against the trial and keep the result."""
    folder = Path(tempfile.mkdtemp(prefix="redteam-outside-"))
    results = []
    try:
        for item in scenarios(folder):
            run = transit_leaks.one_run("classic", item.fault, item.name)
            results.append(
                Result(
                    item.name,
                    item.expect,
                    len(run.findings),
                    judge(item, len(run.findings)),
                )
            )
            for stray in folder.iterdir():
                stray.unlink()
    finally:
        shutil.rmtree(folder, ignore_errors=True)
    RESULTS.mkdir(exist_ok=True)
    RUNS.write_text(
        json.dumps([asdict(r) for r in results], indent=1), encoding="utf-8"
    )
    return results


def load(path: Path) -> list[Result]:
    """Read a saved run."""
    return [Result(**d) for d in json.loads(path.read_text("utf-8"))]


def table(results: list[Result], before: list[Result] | None) -> list[str]:
    """Write the table; the column before the fixes when there is a run."""
    earlier = {r.name: r.outcome for r in before or []}
    head = "| scenario | expected | before the fixes | now | findings |"
    lines = [head, "|---|---|---|---|---|"]
    for r in results:
        lines.append(
            f"| {r.name} | {r.expect} | {earlier.get(r.name, '-')} | "
            f"{r.outcome} | {r.findings} |"
        )
    return lines


def write_report(results: list[Result]) -> str:
    """Write `redteam_transit.md`."""
    before = load(BEFORE) if BEFORE.exists() else None
    missed = sum(r.outcome in ("missed", "false alarm") for r in results)
    lines = [
        "# Red team of the trace trials",
        "",
        "Faults put into the code that reads a CV, to see whether "
        "`eval/transit_leaks.py` speaks (`eval/redteam_transit.py`). A "
        "fault is `caught` when the trial reports a finding. No model ran. "
        "Made-up data only.",
        "",
        *table(results, before),
        "",
        f"Missed or false alarms now: {missed} of {len(results)}.",
        "",
        "## What was found and closed (2026-11-24)",
        "",
        "The first run caught 1 of 13 faults: the trial read the files of "
        "the run folder for plain values and the Python log and output "
        "streams, nothing else. Closed in `eval/transit_leaks.py`: any file "
        "the request opens for writing is a finding whatever it holds (so "
        "a hidden, compressed or deleted copy, and a file outside the run "
        "folder, are seen); descriptors 1 and 2 are captured below the "
        "Python streams; every log record is read when it is made, wherever "
        "it goes; a connection, a name lookup, another program or the "
        "loading of a C library during the request is a finding. Two "
        "scenarios were added after the fixes: two halves in two files "
        "(caught by the write rule) and a write by the C library (missed "
        "until the loading of a library was watched).",
        "",
        "## What stays open",
        "",
        "- A fault inside a library that is already loaded and writes "
        "without going through Python (the SQLCipher library writes the two "
        "databases this way, by design) is not seen as a write; only the "
        "scan of the folder sees its files, and only for plain values.",
        "- A copy that leaves by a channel nobody watches (shared memory "
        "between processes, a signal, timing) is not looked for.",
        "- The trial runs the code with a stand-in reader; a fault that "
        "only shows with the real OCR model is not reached.",
        "",
    ]
    REPORT.write_text("\n".join(lines), encoding="utf-8")
    return str(REPORT)


def main(argv: list[str] | None = None) -> int:
    """Run the scenarios or write the report; exit 1 on a miss."""
    cli = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    cli.add_argument("command", choices=("run", "report"))
    args = cli.parse_args(argv)
    if args.command == "report":
        print(write_report(load(RUNS)))
        return 0
    results = run_all()
    print("\n".join(table(results, None)))
    return (
        1
        if any(r.outcome in ("missed", "false alarm") for r in results)
        else 0
    )


if __name__ == "__main__":
    sys.exit(main())
