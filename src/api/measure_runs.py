"""Start the extraction measures from the System page and read their history.

The measures of `eval/` (`run_extraction`, `posting_styles`,
`posting_trends`) append one line of numbers to a history file when they
end. This module lets the page read that file and start a measure on the
sets that need nothing but the local model, so a person never types a
command to see whether the extraction got better or worse. The ranking and
the fairness measure are started the same way (`CHECKS`). One start may
also run every set, one after the other (`eval.measure_all`): the model
server answers one request at a time, so there is nothing to gain by
starting them together.

The measure is a process of its own, never an import: the application
holds no code of `eval/`, no cloud key (the keys of
`config.EVAL_KEY_VARIABLES` are taken out of the child's environment) and
no cloud client. The set that asks a cloud model for postings (`make` of
`posting_trends`) is not here on purpose: it needs a key and spends money.
The route names a set, never an argument, so a caller cannot start
anything else.

One measure at a time (a lock file with the process number, so a measure
started by `task measure-all`, or one that outlived an API restart, is seen
too) and none while the model is busy with a person's request. A person's
request leaves a mark (`src/model_busy.py`) and a running measure waits
while one is there: with no such rule a ranking took 177 s instead of 15 s.
A person may stop a run from the page. What it does not do: schedule a
run, or keep the text of a posting (the history holds numbers only).
"""

import json
import os
import re
import subprocess
import sys
import threading
import time
import urllib.error
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

import config
from src import model_busy, system
from src.api import health

ROOT = Path(config.__file__).resolve().parent

# The progress line of `eval/progress.py`, read from the end of the log.
PROGRESS = re.compile(
    r"progress ([\w ]+): (\d+)/(\d+), [\d:]+ spent, about ([\d:]+) left"
)
# The line the run of every set prints before each of them.
SET_STARTED = re.compile(r"^(\w+): started$", re.MULTILINE)


@dataclass(frozen=True)
class Spec:
    """One measure a page may start."""

    name: str
    argv: tuple[str, ...]
    # A file the measure needs; without it the set is listed as missing.
    needs: Path | None = None


# Three repeats, as every reported number of the project is measured.
SPECS = {
    spec.name: spec
    for spec in (
        Spec(
            "dev",
            ("-m", "eval.run_extraction", "--repeat", "3"),
        ),
        Spec(
            "general",
            (
                "-m",
                "eval.run_extraction",
                "--path",
                "eval/postings_general.jsonl",
                "--label",
                "general",
                "--repeat",
                "3",
            ),
        ),
        Spec(
            "real",
            (
                "-m",
                "eval.run_extraction",
                "--path",
                "data/real-postings/postings.jsonl",
                "--label",
                "real",
                "--repeat",
                "3",
            ),
            ROOT / "data" / "real-postings" / "postings.jsonl",
        ),
        Spec("layouts", ("-m", "eval.posting_styles", "--repeat", "3")),
        Spec(
            "trends",
            ("-m", "eval.posting_trends", "run", "--repeat", "3"),
            ROOT / "data" / "posting-trends" / "set.jsonl",
        ),
    )
}


# The measures of what happens after the extraction: the ranking of a pool
# and whether a protected line changes anything. Kept apart from `SPECS`:
# their numbers are of another kind, go to another file and are not part of
# the run of every set. The ranking is run once (the repeats of a report
# take twice as long) on the dev side only, and the fairness test without
# writing the result files of the repository.
CHECKS = {
    spec.name: spec
    for spec in (
        Spec("match", ("-m", "eval.run_matching", "--repeat", "1")),
        Spec("fairness", ("-m", "eval.fairness", "--no-files")),
    )
}

# Every set in one run. Not in `SPECS`: that list is what this run walks.
EVERY = Spec("all", ("-m", "eval.measure_all"))


def model_ready() -> bool:
    """Say whether the language model is downloaded and the server answers.

    A measure calls the model from its first posting: without it the
    process starts, gets a 404 and ends `failed` with no reason on the page
    (seen on 2026-12-10 on a new installation). Only the language model is
    asked for: no measure reads a page, so the OCR model is not needed.
    """
    try:
        tags = health.get_json("/api/tags")
    except (OSError, ValueError, urllib.error.URLError):
        return False
    names = {m.get("name") for m in tags.get("models", [])}
    return config.LLM_MODEL in names


class NotStartedError(Exception):
    """A measure was refused; `code` says why.

    `running`, `busy`, `model` (not downloaded) or `missing` (no file).
    """

    def __init__(self, code: str) -> None:
        """Keep the reason code for the route."""
        super().__init__(code)
        self.code = code


class Activity:
    """The requests that use the model, as marks a measure can see."""

    def __init__(self, marks: model_busy.Marks | None = None) -> None:
        """Keep the marks; tests give a folder of their own."""
        self.marks = marks or model_busy.Marks()

    def hold(self) -> model_busy.Hold:
        """Return a `with` block that marks a request as using the model."""
        return model_busy.Hold(self.marks)

    def busy(self) -> bool:
        """Say whether a request is using the model now."""
        return self.marks.busy()


class Lock:
    """A file with the number of the process that measures now.

    The API starts a measure as a process of its own, so a restart of the
    API leaves it running and a second API (or `task measure-all`) does not
    know. The file is what they all look at; a number of a process that is
    gone is a stale lock and is removed. So is a number another process got
    since: "stop" signals the holder, and it must not end a stranger.
    """

    def __init__(self, path: Path, is_alive=system.alive) -> None:
        """Keep the file; tests give a stand-in `is_alive`."""
        self.path = path
        self.is_alive = is_alive

    def holder(self) -> dict | None:
        """Return `{"pid", "set"}` of the live holder, or None when free."""
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
            pid = int(data["pid"])
        except (OSError, ValueError, KeyError, TypeError):
            self.path.unlink(missing_ok=True)
            return None
        # 0 and below mean a group or every process to `os.kill`.
        if (
            pid <= 0
            or not self.is_alive(pid)
            or data.get("born") != system.born(pid)
        ):
            self.path.unlink(missing_ok=True)
            return None
        return {"pid": pid, "set": str(data.get("set", ""))}

    def take(self, pid: int, name: str) -> bool:
        """Write the lock for a process; False when another one holds it.

        A lock already written for this process and this name counts as
        taken: the API writes it for the run of every set, which then asks
        for it itself.
        """
        self.path.parent.mkdir(parents=True, exist_ok=True)
        for _ in range(2):
            held = self.holder()
            if held is not None:
                return held == {"pid": pid, "set": name}
            try:
                fd = os.open(self.path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            except FileExistsError:
                continue
            with os.fdopen(fd, "w", encoding="utf-8") as out:
                json.dump(
                    {"pid": pid, "set": name, "born": system.born(pid)}, out
                )
            return True
        return False

    def release(self, pid: int) -> None:
        """Remove the lock when it is this process's."""
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return
        if data.get("pid") == pid:
            self.path.unlink(missing_ok=True)


def start_process(
    argv: list[str], log: Path, env: dict[str, str]
) -> subprocess.Popen:
    """Start a measure with its output in a file the page reads."""
    log.parent.mkdir(parents=True, exist_ok=True)
    with log.open("wb") as out:
        return system.Child(
            argv,
            cwd=ROOT,
            env=env,
            stdout=out,
            stderr=subprocess.STDOUT,
            stdin=subprocess.DEVNULL,
        )


def clean_env(source: dict[str, str]) -> dict[str, str]:
    """Return an environment with no cloud key and an unbuffered output."""
    env = {
        k: v for k, v in source.items() if k not in config.EVAL_KEY_VARIABLES
    }
    env["PYTHONUNBUFFERED"] = "1"
    return env


def moved(before: dict, after: dict) -> list[dict]:
    """List what moved past the spread between two runs of a set.

    Each entry names a group (a look, a layout, a posting) and a metric,
    with the two values; the total is named `all`. A group in one run only
    is left out: it is a change of the set, not of the extraction.
    """
    entries = []
    pairs = [("all", before, after)]
    old = {g["name"]: g for g in before.get("groups", [])}
    for group in after.get("groups", []):
        if group["name"] in old:
            pairs.append((group["name"], old[group["name"]], group))
    for name, was, now in pairs:
        for metric in ("precision", "recall"):
            if abs(now[metric] - was[metric]) >= config.MEASURE_NOISE:
                entries.append(
                    {
                        "group": name,
                        "metric": metric,
                        "before": was[metric],
                        "after": now[metric],
                    }
                )
    return entries


def read_history(
    path: Path, needed: tuple[str, ...] = ("set", "when", "precision")
) -> list[dict]:
    """Read a history, oldest first, skipping a line that does not parse.

    A run stopped while writing leaves half a line; it must not hide the
    ones before it. A line without the `needed` keys is skipped too.
    """
    if not path.exists():
        return []
    runs = []
    for line in path.read_text(encoding="utf-8").splitlines():
        try:
            data = json.loads(line)
        except json.JSONDecodeError:
            continue
        if isinstance(data, dict) and set(needed) <= set(data):
            runs.append(data)
    return runs


class Measurer:
    """Start one measure at a time and report the history and the run."""

    def __init__(
        self,
        history: Path | None = None,
        log: Path | None = None,
        launch: Callable[
            [list[str], Path, dict[str, str]], subprocess.Popen
        ] = start_process,
        environ: dict[str, str] | None = None,
        activity: Activity | None = None,
        lock: Lock | None = None,
        ready: Callable[[], bool] | None = None,
    ) -> None:
        """Give the files and the launcher; tests give stand-ins.

        `ready` says whether the model can be asked. It is none (always
        ready) unless the real application sets `model_ready`, so a test
        or a measure of its own never asks a model server.
        """
        self.history = history or config.MEASURE_HISTORY_PATH
        self.log = log or self.history.with_name("measure-run.txt")
        self.check_history = self.history.with_name("check-history.jsonl")
        self.launch = launch
        self.ready = ready or (lambda: True)
        self.environ = environ
        self.activity = activity or Activity()
        self.claim = lock or Lock(self.history.with_name("measure-run.lock"))
        self.guard = threading.Lock()
        self.process: subprocess.Popen | None = None
        self.running = ""
        self.started = 0.0
        self.stopped = False

    def finished(self) -> int | None:
        """Return the exit code of the run, or None while it goes on."""
        if self.process is None:
            return None
        return self.process.poll()

    def start(self, name: str) -> None:
        """Start a measure of `SPECS` or `CHECKS`, or every set (`all`).

        Raises:
            KeyError: For a name that is not a set.
            NotStartedError: With `running` while a measure goes on, `busy`
                while a request uses the model, `model` while the language
                model is not downloaded, `missing` when the set's file is
                not there.
        """
        history = self.history
        if name == EVERY.name:
            spec = EVERY
        elif name in CHECKS:
            spec = CHECKS[name]
            history = self.check_history
        else:
            spec = SPECS[name]
        with self.guard:
            if self.process is not None and self.finished() is None:
                raise NotStartedError("running")
            if self.process is not None:
                self.claim.release(self.process.pid)
            # A measure of another start (before an API restart, or a task
            # run by hand) holds the lock though this object never saw it.
            if self.claim.holder() is not None:
                raise NotStartedError("running")
            if self.activity.busy():
                raise NotStartedError("busy")
            if not self.ready():
                raise NotStartedError("model")
            if spec.needs is not None and not spec.needs.exists():
                raise NotStartedError("missing")
            argv = [
                sys.executable,
                *spec.argv,
                "--history",
                str(history),
            ]
            source = (
                self.environ if self.environ is not None else dict(os.environ)
            )
            self.process = self.launch(argv, self.log, clean_env(source))
            self.claim.take(self.process.pid, name)
            self.running = name
            self.started = time.time()
            self.stopped = False

    def stop(self) -> None:
        """Ask the running measure to end; nothing happens when none runs.

        A measure of this object is ended through its process; one started
        elsewhere is told through its number in the lock (`task
        measure-all` ends the process it started when told).
        """
        with self.guard:
            if self.process is not None and self.finished() is None:
                self.stopped = True
                self.process.terminate()
                return
            held = self.claim.holder()
            if held is not None:
                system.end(held["pid"])

    def progress(self) -> dict | None:
        """Read how far the run is from the last line of its log."""
        try:
            text = self.log.read_text(encoding="utf-8", errors="replace")
        except OSError:
            return None
        current = ""
        if self.running == EVERY.name:
            # Only the lines of the set measured now count: the lines before
            # belong to the sets already done.
            starts = list(SET_STARTED.finditer(text))
            if not starts:
                return None
            current = starts[-1][1]
            text = text[starts[-1].end() :]
        # The run of every set counts its sets too; that line is not the
        # progress of a set.
        found = [f for f in PROGRESS.findall(text[-4000:]) if f[0] != "sets"]
        if not found:
            return None
        _, done, total, left = found[-1]
        # The measure says so when it waits for a person's request.
        last = [ln for ln in text[-4000:].splitlines() if ln.strip()][-1:]
        result = {
            "done": int(done),
            "total": int(total),
            "left": left,
            "waiting": bool(last) and last[0].startswith("waiting:"),
        }
        if current:
            result |= {
                "current": current,
                "index": list(SPECS).index(current) + 1,
                "sets": len(SPECS),
            }
        return result

    def state(self) -> dict:
        """Return the run, the sets and the last runs of each, for the page."""
        with self.guard:
            code = self.finished()
            if self.process is not None and code is not None:
                self.claim.release(self.process.pid)
            held = self.claim.holder()
            if self.process is not None and code is None:
                run = {
                    "state": "running",
                    "set": self.running,
                    "progress": self.progress(),
                }
            elif held is not None:
                # Started by a task, or before this API started again.
                run = {
                    "state": "running",
                    "set": held["set"],
                    "progress": None,
                }
            elif self.process is None:
                run = {"state": "idle", "set": "", "progress": None}
            else:
                end = (
                    "stopped"
                    if self.stopped
                    else "done"
                    if code == 0
                    else "failed"
                )
                run = {"state": end, "set": self.running, "progress": None}
        runs = read_history(self.history)
        names = list(dict.fromkeys([*SPECS, *(r["set"] for r in runs)]))
        sets = []
        for name in names:
            rows = [r for r in runs if r["set"] == name]
            spec = SPECS.get(name)
            sets.append(
                {
                    "name": name,
                    "startable": spec is not None
                    and (spec.needs is None or spec.needs.exists()),
                    "runs": rows[-config.MEASURE_RUNS_SHOWN :],
                    "moved": moved(rows[-2], rows[-1])
                    if len(rows) > 1
                    else [],
                }
            )
        done = read_history(self.check_history, ("check", "when", "numbers"))
        checks = [
            {
                "name": name,
                "runs": [r for r in done if r["check"] == name][
                    -config.MEASURE_RUNS_SHOWN :
                ],
            }
            for name in CHECKS
        ]
        return {
            "run": run,
            "sets": sets,
            "checks": checks,
            "noise": config.MEASURE_NOISE,
            # Asked only while nothing runs: a run proves the model is there.
            "model_ready": run["state"] == "running" or self.ready(),
        }
