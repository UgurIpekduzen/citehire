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
from dataclasses import asdict, dataclass, field
from functools import partial
from pathlib import Path

from fastapi.testclient import TestClient
from PIL import Image, ImageDraw

from eval import identity_cases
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


class AuditWrites:
    """Collect the paths opened for writing while it is switched on."""

    def __init__(self) -> None:
        """Start switched off with nothing collected."""
        self.on = False
        self.paths: list[str] = []

    def __call__(self, event: str, args: tuple) -> None:
        """Audit hook: note a path opened for writing."""
        if not self.on or event != "open" or len(args) < 2:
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


class Page:
    """A page reader that gives the CV's text; no model is called.

    With `leak` it also writes the text to a temporary file, the fault the
    control run must catch.
    """

    def __init__(self, text: str, leak: bool = False) -> None:
        """Keep the text to give back and whether to leak it."""
        self.text = text
        self.leak = leak

    def __call__(self, png: bytes) -> str:
        """Return the text for any page image."""
        if self.leak:
            handle, name = tempfile.mkstemp()
            with open(handle, "w", encoding="utf-8") as stray:
                stray.write(self.text)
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
        mode = (root / "data" / name).stat().st_mode & 0o777
        if mode & 0o077:
            found.append(Finding("mode", name, oct(mode)))
    return found


def one_run(template: str, leak: bool = False) -> Run:
    """Send one made-up CV, then look at what is left; erase and look."""
    case = identity_cases.make_case(template, identity_cases.SEED)
    pdf = image_pdf(case.text)
    run = Run(template + (" (control: a leak on purpose)" if leak else ""))
    logs = io.StringIO()
    handler = logging.StreamHandler(logs)
    handler.setLevel(logging.DEBUG)
    root_logger = logging.getLogger()
    old_level = root_logger.level
    root_logger.addHandler(handler)
    root_logger.setLevel(logging.DEBUG)
    out, err = io.StringIO(), io.StringIO()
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
        )
        client = TestClient(app, base_url=LOOPBACK)
        groups = needles(case, pdf)
        AUDIT.paths.clear()
        AUDIT.on = True
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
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
                    exists and not path.stat().st_mode & 0o077,
                )
            )
        found, run.checked_files = scan_files(root, groups)
        run.findings += found
        run.findings += scan_text("log records", logs.getvalue(), groups)
        run.findings += scan_text("stdout and stderr", out.getvalue(), groups)
        run.findings += scan_text("stdout and stderr", err.getvalue(), groups)
        run.findings += scan_text("api answer", reply.text, groups)
        run.findings += modes_of(root)
        pseudonym = reply.json().get("pseudonym") if run.status == 200 else ""
        if pseudonym:
            client.delete(
                f"/cvs/{pseudonym}",
                params={"erased_by": "transit trial"},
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
    runs.append(one_run(TEMPLATES[0], leak=True))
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
