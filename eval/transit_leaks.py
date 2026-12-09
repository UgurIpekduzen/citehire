"""Where a CV leaves a trace while it is taken in through the API.

A made-up CV (Faker identity values written into it by
`eval/identity_cases.py`) is drawn as an image-only PDF and sent to
`POST /cvs/file` of an API built over stores in a temporary folder, with a
stand-in for the OCR model that gives the CV's text. While the request runs,
an audit hook lists every file the process opens for writing. After it, the
rules below look at everything the run left behind:

- every file opened for writing is named (path kind, size, owner-only or not);
- no file under the run's folders holds an identity value, the CV body or the
  uploaded bytes in plain form (the two databases are encrypted, so a
  plain match there would mean the key was not used);
- the log records and everything written to standard output and error hold
  no identity value, no CV text and no token;
- after an erasure (`DELETE /cvs/{pseudonym}`) no file holds the CV body or
  an identity value either;
- the files of the stores are readable by the owner only.

What it does not do: watch the OCR server (a separate process, it gets the
page images by design), read the memory of the process or the swap, or see a
local program that reads the loopback. Those are named as limits in the
report. Only made-up data is used; no model runs, a few seconds.

`python -m eval.transit_leaks run` runs it, `report` writes
`eval/results/transit_leaks.md`.
"""

import argparse
import contextlib
import io
import json
import logging
import os
import sys
import tempfile
from collections.abc import Callable
from dataclasses import asdict, dataclass, field
from functools import partial
from pathlib import Path

from fastapi.testclient import TestClient
from PIL import Image, ImageDraw

from eval import identity_cases
from src import model_busy, private_file
from src.api import measure_runs
from src.api.app import create_app
from src.api.repository import Repository
from src.identity import intake
from src.knowledge import ocr
from tests.test_api import KEY, LOOPBACK, QuotingJudge, fake_extraction

RESULTS = Path(__file__).parent / "results"
RUNS = RESULTS / "transit_leaks.json"
REPORT = RESULTS / "transit_leaks.md"
TOKEN = "transit-token-" + "t" * 24
TEMPLATES = ("classic", "labeled", "turkish", "two_phones")
WRITE_FLAGS = ("w", "a", "x", "+")
# Paths the interpreter writes by itself (bytecode, the audit of the
# runner's own files) say nothing about a CV.
IGNORED_PARTS = ("__pycache__", "/proc/", "/dev/")
# A request that only reads a CV and stores it has no business opening a
# connection, looking up a name or starting another program: the text of a
# CV could leave that way, past every file and log.
WATCHED_EVENTS = (
    "socket.connect",
    "socket.getaddrinfo",
    "subprocess.Popen",
    "os.system",
    "os.exec",
    "os.posix_spawn",
    "os.spawn",
    "ctypes.dlopen",
)


@dataclass
class Written:
    """One file the process opened for writing during the request."""

    kind: str
    size: int
    owner_only: bool


@dataclass
class Finding:
    """One thing a rule saw: where it was and what it matched."""

    rule: str
    where: str
    what: str


@dataclass
class Run:
    """The result for one made-up CV."""

    template: str
    status: int = 0
    written: list[Written] = field(default_factory=list)
    findings: list[Finding] = field(default_factory=list)
    checked_files: int = 0


def inside_own_pair() -> bool:
    """Say whether the standard library is joining two sockets of its own.

    Windows has no socket pair, so the event loop of the API makes one by
    connecting to itself on the loopback. Nothing of a request is in it.
    """
    frame = sys._getframe()
    while frame is not None:
        if (
            frame.f_code.co_name == "_fallback_socketpair"
            and frame.f_globals.get("__name__") == "socket"
        ):
            return True
        frame = frame.f_back
    return False


class AuditWrites:
    """Collect the paths opened for writing while it is switched on."""

    def __init__(self) -> None:
        """Start switched off with nothing collected."""
        self.on = False
        self.paths: list[str] = []
        self.events: list[str] = []

    def __call__(self, event: str, args: tuple) -> None:
        """Audit hook: note a path opened for writing, or a watched event."""
        if not self.on:
            return
        if event in WATCHED_EVENTS:
            if event != "socket.connect" or not inside_own_pair():
                self.events.append(event)
            return
        if event != "open" or len(args) < 2:
            return
        path, mode, flags = args[0], args[1], args[2] if len(args) > 2 else 0
        if not isinstance(path, str):
            return
        if isinstance(mode, str):
            writes = any(flag in mode for flag in WRITE_FLAGS)
        else:
            # os.open (what mkstemp and sqlite wrappers use) gives flags.
            mask = os.O_WRONLY | os.O_RDWR | os.O_CREAT
            writes = isinstance(flags, int) and bool(flags & mask)
        if writes and not any(part in path for part in IGNORED_PARTS):
            self.paths.append(path)


AUDIT = AuditWrites()
sys.addaudithook(AUDIT)


def image_pdf(text: str) -> bytes:
    """Draw the text onto an image-only PDF, as a scanned CV would be."""
    image = Image.new("RGB", (800, 1000), "white")
    draw = ImageDraw.Draw(image)
    for number, line in enumerate(text.splitlines()[:60]):
        draw.text((20, 15 + number * 15), line, fill="black")
    buffer = io.BytesIO()
    image.save(buffer, format="PDF")
    return buffer.getvalue()


def plain_leak(text: str) -> None:
    """The fault the control run must catch: the text into a temp file."""
    handle, _ = tempfile.mkstemp()
    with open(handle, "w", encoding="utf-8") as stray:
        stray.write(text)


class Page:
    """A page reader that gives the CV's text; no model is called.

    A `leak` function, when given, is called with the text first: it stands
    for a fault in the code that reads or keeps the CV.
    """

    def __init__(self, text: str, leak: Callable[[str], None] | None = None):
        """Keep the text to give back and the fault to carry out."""
        self.text = text
        self.leak = leak

    def __call__(self, png: bytes) -> str:
        """Return the text for any page image."""
        if self.leak:
            self.leak(self.text)
        return self.text


def nothing() -> None:
    """Stands for unloading the OCR model."""


def kind_of(path: Path, root: Path) -> str:
    """Name a path by what it is for, without the folder it sits in."""
    try:
        relative = path.relative_to(root)
    except ValueError:
        return "outside the run folder (" + path.suffix + ")"
    return "run folder: " + ".".join(relative.name.split(".")[-1:])


def needles(case: identity_cases.Case, pdf: bytes) -> dict[str, list[bytes]]:
    """The byte strings that must not be found in a file, by group."""
    ident = [v.encode() for v in case.canaries() if len(v) >= 4]
    body = [case.body.strip().splitlines()[0].encode()] if case.body else []
    return {
        "identity value": ident,
        "CV body": [b for b in body if len(b) >= 12],
        "uploaded bytes": [pdf[:4096]] if len(pdf) >= 4096 else [pdf],
        "token": [TOKEN.encode()],
    }


def scan_files(root: Path, groups: dict[str, list[bytes]]) -> tuple:
    """Look in every file under the folder for the needles (plain bytes)."""
    found: list[Finding] = []
    count = 0
    for path in sorted(root.rglob("*")):
        if not path.is_file():
            continue
        count += 1
        data = path.read_bytes()
        for group, values in groups.items():
            for value in values:
                if value in data:
                    found.append(Finding("file", kind_of(path, root), group))
                    break
    return found, count


def scan_text(label: str, text: str, groups: dict) -> list[Finding]:
    """Look in captured text (logs, output) for the needles."""
    found = []
    for group, values in groups.items():
        for value in values:
            if value.decode("utf-8", "ignore") in text:
                found.append(Finding("text", label, group))
                break
    return found


def modes_of(root: Path) -> list[Finding]:
    """Flag a store file that other users on the machine could read."""
    found = []
    for name in ("id.db", "work.db"):
        path = root / "data" / name
        if private_file.exposed(path):
            mode = path.stat().st_mode & 0o777
            found.append(Finding("mode", name, oct(mode)))
    return found


class FdCapture:
    """Hold what is written to descriptors 1 and 2, past the Python streams.

    A write by `os.write` or by a library in C does not pass `sys.stdout`,
    so the capture of the Python streams alone would not see it.
    """

    def __enter__(self) -> "FdCapture":
        """Point descriptors 1 and 2 at files of our own."""
        sys.stdout.flush()
        sys.stderr.flush()
        self.files = {n: tempfile.TemporaryFile() for n in (1, 2)}
        self.saved = {n: os.dup(n) for n in (1, 2)}
        for number, file in self.files.items():
            os.dup2(file.fileno(), number)
        self.text = ""
        return self

    def __exit__(self, *exc: object) -> None:
        """Put the descriptors back and read what was written."""
        sys.stdout.flush()
        sys.stderr.flush()
        for number, keep in self.saved.items():
            os.dup2(keep, number)
            os.close(keep)
        parts = []
        for file in self.files.values():
            file.seek(0)
            parts.append(file.read().decode("utf-8", "ignore"))
            file.close()
        self.text = "\n".join(parts)


class RecordTap:
    """Collect the message of every log record made, wherever it goes.

    A handler on the root logger misses a logger that does not propagate;
    the record factory sees each record when it is made.
    """

    def __init__(self) -> None:
        """Keep the factory that is in place now."""
        self.old = logging.getLogRecordFactory()
        self.messages: list[str] = []

    def __call__(self, *args: object, **kwargs: object) -> logging.LogRecord:
        """Make the record as before and keep its message."""
        record = self.old(*args, **kwargs)
        try:
            self.messages.append(record.getMessage())
        except (TypeError, ValueError):
            self.messages.append(str(record.msg))
        return record

    def __enter__(self) -> "RecordTap":
        """Start collecting."""
        logging.setLogRecordFactory(self)
        return self

    def __exit__(self, *exc: object) -> None:
        """Put the old factory back."""
        logging.setLogRecordFactory(self.old)


def trace_findings(root: Path) -> list[Finding]:
    """Turn what the audit hook saw into findings.

    A request that takes a CV in has no reason to write a file with Python
    (the databases are written by the SQLCipher library and are not seen
    here), so any write is a finding, wherever it went and whatever it was
    made of: a hidden or compressed copy, or a file deleted again.
    """
    found = [
        Finding("write", kind_of(Path(name), root), "opened for writing")
        for name in sorted(set(AUDIT.paths))
    ]
    found += [
        Finding("event", name, "watched call during the request")
        for name in sorted(set(AUDIT.events))
    ]
    return found


def one_run(
    template: str,
    leak: Callable[[str], None] | None = None,
    label: str = "",
) -> Run:
    """Send one made-up CV, then look at what is left; erase and look."""
    case = identity_cases.make_case(template, identity_cases.SEED)
    pdf = image_pdf(case.text)
    run = Run(template + (f" ({label})" if label else ""))
    logs = io.StringIO()
    handler = logging.StreamHandler(logs)
    handler.setLevel(logging.DEBUG)
    root_logger = logging.getLogger()
    old_level = root_logger.level
    root_logger.addHandler(handler)
    root_logger.setLevel(logging.DEBUG)
    out, err = io.StringIO(), io.StringIO()
    tap = RecordTap()
    with tempfile.TemporaryDirectory() as folder:
        root = Path(folder)
        (root / "tmp").mkdir()
        (root / "data").mkdir()
        previous = tempfile.tempdir
        tempfile.tempdir = str(root / "tmp")
        store = intake.Store(root / "data" / "id.db", KEY)
        repository = Repository(root / "data" / "work.db", KEY)
        app = create_app(
            store,
            extractor=fake_extraction,
            judge=QuotingJudge(),
            repository=repository,
            read_files=partial(
                ocr.read_many,
                read_page=Page(case.text, leak),
                unload=nothing,
            ),
            token=TOKEN,
            # A request holds a lock on a file for a running measure
            # (`src/model_busy.py`); the file is opened for reading and
            # made here, in the run folder, not in the repository.
            measures=measure_runs.Measurer(
                history=root / "data" / "history.jsonl",
                activity=measure_runs.Activity(
                    model_busy.Marks(root / "data" / "busy.lock")
                ),
            ),
        )
        client = TestClient(
            app, base_url=LOOPBACK, raise_server_exceptions=False
        )
        groups = needles(case, pdf)
        AUDIT.paths.clear()
        AUDIT.events.clear()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            with FdCapture() as fds, tap:
                AUDIT.on = True
                reply = client.post(
                    "/cvs/file",
                    content=pdf,
                    headers={"Content-Type": "application/pdf"},
                )
                AUDIT.on = False
        run.status = reply.status_code
        seen = sorted(set(AUDIT.paths))
        for name in seen:
            path = Path(name)
            exists = path.is_file()
            run.written.append(
                Written(
                    kind_of(path, root),
                    path.stat().st_size if exists else 0,
                    exists and not private_file.exposed(path),
                )
            )
        found, run.checked_files = scan_files(root, groups)
        run.findings += found
        run.findings += trace_findings(root)
        run.findings += scan_text("descriptors 1 and 2", fds.text, groups)
        run.findings += scan_text(
            "log record messages", "\n".join(tap.messages), groups
        )
        run.findings += scan_text(
            "answer headers", str(dict(reply.headers)), groups
        )
        run.findings += scan_text("log records", logs.getvalue(), groups)
        run.findings += scan_text("stdout and stderr", out.getvalue(), groups)
        run.findings += scan_text("stdout and stderr", err.getvalue(), groups)
        run.findings += scan_text("api answer", reply.text, groups)
        run.findings += modes_of(root)
        pseudonym = reply.json().get("pseudonym") if run.status == 200 else ""
        if pseudonym:
            client.delete(
                f"/cvs/{pseudonym}",
                params={"erased_by": "recruiter"},
                headers={"Authorization": f"Bearer {TOKEN}"},
            )
            after, _ = scan_files(root, groups)
            run.findings += [
                Finding("after erasure", f.where, f.what) for f in after
            ]
        client.close()
        store.close()
        repository.connection.close()
        tempfile.tempdir = previous
    root_logger.removeHandler(handler)
    root_logger.setLevel(old_level)
    return run


def run_all() -> list[Run]:
    """Run every template and keep the result."""
    runs = [one_run(t) for t in TEMPLATES]
    runs.append(
        one_run(
            TEMPLATES[0],
            plain_leak,
            "control: a leak on purpose",
        )
    )
    RESULTS.mkdir(exist_ok=True)
    RUNS.write_text(
        json.dumps([asdict(r) for r in runs], indent=1), encoding="utf-8"
    )
    return runs


def load_runs() -> list[Run]:
    """Read the runs saved by `run`."""
    data = json.loads(RUNS.read_text(encoding="utf-8"))
    return [
        Run(
            d["template"],
            d["status"],
            [Written(**w) for w in d["written"]],
            [Finding(**f) for f in d["findings"]],
            d["checked_files"],
        )
        for d in data
    ]


def table(runs: list[Run]) -> list[str]:
    """Write the table of runs: status, files written, findings."""
    lines = [
        "| CV | status | files written | files scanned | findings |",
        "|---|---|---|---|---|",
    ]
    for r in runs:
        lines.append(
            f"| {r.template} | {r.status} | {len(r.written)} | "
            f"{r.checked_files} | {len(r.findings)} |"
        )
    return lines


def write_report(runs: list[Run]) -> str:
    """Write `transit_leaks.md` from the saved runs."""
    kinds: dict[str, Written] = {}
    for r in runs:
        for w in r.written:
            kinds.setdefault(w.kind, w)
    lines = [
        "# Traces of a CV in transit",
        "",
        "Made-up CVs (Faker identity values) sent to `POST /cvs/file` over "
        "stores in a temporary folder, with a stand-in for the OCR model "
        "(`eval/transit_leaks.py`). No model ran. Made-up data only.",
        "",
        *table(runs),
        "",
        "## Files opened for writing during the request",
        "",
        "Seen by an audit hook of the interpreter, so only writes made by "
        "Python code. The two databases are written by the SQLCipher "
        "library (C code) and do not show here; they are covered by the "
        "scan of every file in the run folder instead.",
        "",
        "| file kind | owner only |",
        "|---|---|",
    ]
    for kind, w in sorted(kinds.items()):
        lines.append(f"| {kind} | {'yes' if w.owner_only else 'no'} |")
    lines += ["", "## Findings", ""]
    every = [(r.template, f) for r in runs for f in r.findings]
    if not every:
        lines.append(
            "None: no identity value, CV body, uploaded bytes or token in "
            "any file, log, output or answer, before or after an erasure."
        )
    for template, f in every:
        lines.append(f"- {template}: {f.rule}, {f.where}: {f.what}")
    lines += [
        "",
        "## The OCR server, looked at by hand (2026-11-24)",
        "",
        "Not a part of the automatic run: it needs the container and the "
        "GPU. A page image with a random made-up string was read through "
        "`ocr.recognise_page` (the model read it back, so the image did "
        "reach it). Afterwards the string was searched for in the whole "
        "model folder (`/root/.ollama`) and in `/tmp` of the container: 0 "
        "files. No file of the model folder or `/tmp` was written in the "
        "ten minutes after the request. The 113-byte files in `/tmp` are "
        "GGUF headers (model probing), not page data. The compose file "
        "sets no debug logging (`OLLAMA_DEBUG` is not set), so the server "
        "logs the request line only: time, status, address and path.",
        "",
        "Limit of this check: the log file of the container holds a NUL "
        "byte (probably from a machine crash), so `docker logs` stops "
        "before the recent lines and the string could not be searched in "
        "the log itself. A fresh container (`task down`, `task up`) "
        "starts a clean log.",
        "",
        "## What this does not cover",
        "",
        "- The memory of the API process and the swap file: a CV is held as "
        "Python bytes and strings until they are freed, and freed memory is "
        "not wiped. A program with the owner's rights can read the process "
        "memory and the owner-only files alike, so this is not closed by a "
        "change here.",
        "- A program on the same machine that reads the loopback or the "
        "owner's files (the files are owner-only; the connection is plain "
        "HTTP on 127.0.0.1).",
        "- Files of the browser (its cache or downloads) and of the "
        "operating system.",
        "",
    ]
    REPORT.write_text("\n".join(lines), encoding="utf-8")
    return str(REPORT)


def main(argv: list[str] | None = None) -> int:
    """Run the trial or write its report; exit 1 on a finding."""
    cli = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    cli.add_argument("command", choices=("run", "report"))
    args = cli.parse_args(argv)
    if args.command == "report":
        print(write_report(load_runs()))
        return 0
    runs = run_all()
    print("\n".join(table(runs)))
    real = [r for r in runs if "control" not in r.template]
    caught = any(r.findings for r in runs if "control" in r.template)
    return (
        1
        if (any(r.findings or r.status != 200 for r in real) or not caught)
        else 0
    )


if __name__ == "__main__":
    sys.exit(main())
