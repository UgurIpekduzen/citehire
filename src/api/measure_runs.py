"""Start the extraction measures from the System page and read their history.

The measures of `eval/` (`run_extraction`, `posting_styles`,
`posting_trends`) append one line of numbers to a history file when they
end. This module lets the page read that file and start a measure on the
sets that need nothing but the local model, so a person never types a
command to see whether the extraction got better or worse.

The measure is a process of its own, never an import: the application
holds no code of `eval/`, no cloud key (the keys of
`config.EVAL_KEY_VARIABLES` are taken out of the child's environment) and
no cloud client. The set that asks a cloud model for postings (`make` of
`posting_trends`) is not here on purpose: it needs a key and spends money.
The route names a set, never an argument, so a caller cannot start
anything else.

One measure at a time, and none while the model is busy with a person's
request (a ranking, a CV read): both would slow each other down on the one
model server. What it does not do: stop a run, schedule one, or keep the
text of a posting (the history holds numbers only).
"""

import json
import os
import re
import subprocess
import sys
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

import config

ROOT = Path(config.__file__).resolve().parent

# The progress line of `eval/progress.py`, read from the end of the log.
PROGRESS = re.compile(
    r"progress [\w ]+: (\d+)/(\d+), [\d:]+ spent, about ([\d:]+) left"
)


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


class NotStartedError(Exception):
    """A measure was refused; `code` says why (`running` or `busy`)."""

    def __init__(self, code: str) -> None:
        """Keep the reason code for the route."""
        super().__init__(code)
        self.code = code


class Activity:
    """Count the requests that use the model, to keep a measure from them."""

    def __init__(self) -> None:
        """Start with none."""
        self.lock = threading.Lock()
        self.count = 0

    def __enter__(self) -> "Activity":
        """Note a request that uses the model."""
        with self.lock:
            self.count += 1
        return self

    def __exit__(self, *_: object) -> None:
        """Note that it ended, however it ended."""
        with self.lock:
            self.count -= 1

    def busy(self) -> bool:
        """Say whether a request is using the model now."""
        with self.lock:
            return self.count > 0


def start_process(
    argv: list[str], log: Path, env: dict[str, str]
) -> subprocess.Popen:
    """Start a measure with its output in a file the page reads."""
    log.parent.mkdir(parents=True, exist_ok=True)
    with log.open("wb") as out:
        return subprocess.Popen(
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


def read_history(path: Path) -> list[dict]:
    """Read the history, oldest first, skipping a line that does not parse.

    A run stopped while writing leaves half a line; it must not hide the
    ones before it.
    """
    if not path.exists():
        return []
    runs = []
    for line in path.read_text(encoding="utf-8").splitlines():
        try:
            data = json.loads(line)
        except json.JSONDecodeError:
            continue
        if isinstance(data, dict) and {"set", "when", "precision"} <= set(
            data
        ):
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
    ) -> None:
        """Give the files and the launcher; tests give stand-ins."""
        self.history = history or config.MEASURE_HISTORY_PATH
        self.log = log or self.history.with_name("measure-run.txt")
        self.launch = launch
        self.environ = environ
        self.activity = activity or Activity()
        self.lock = threading.Lock()
        self.process: subprocess.Popen | None = None
        self.running = ""
        self.started = 0.0

    def finished(self) -> int | None:
        """Return the exit code of the run, or None while it goes on."""
        if self.process is None:
            return None
        return self.process.poll()

    def start(self, name: str) -> None:
        """Start a measure of `SPECS`.

        Raises:
            KeyError: For a name that is not a set.
            NotStartedError: With `running` while a measure goes on, `busy`
                while a request uses the model, `missing` when the set's
                file is not there.
        """
        spec = SPECS[name]
        with self.lock:
            if self.process is not None and self.finished() is None:
                raise NotStartedError("running")
            if self.activity.busy():
                raise NotStartedError("busy")
            if spec.needs is not None and not spec.needs.exists():
                raise NotStartedError("missing")
            argv = [
                sys.executable,
                *spec.argv,
                "--history",
                str(self.history),
            ]
            source = (
                self.environ if self.environ is not None else dict(os.environ)
            )
            self.process = self.launch(argv, self.log, clean_env(source))
            self.running = name
            self.started = time.time()

    def progress(self) -> dict | None:
        """Read how far the run is from the last line of its log."""
        try:
            text = self.log.read_text(encoding="utf-8", errors="replace")
        except OSError:
            return None
        found = PROGRESS.findall(text[-4000:])
        if not found:
            return None
        done, total, left = found[-1]
        return {"done": int(done), "total": int(total), "left": left}

    def state(self) -> dict:
        """Return the run, the sets and the last runs of each, for the page."""
        with self.lock:
            code = self.finished()
            if self.process is None:
                run = {"state": "idle", "set": "", "progress": None}
            elif code is None:
                run = {
                    "state": "running",
                    "set": self.running,
                    "progress": self.progress(),
                }
            else:
                run = {
                    "state": "done" if code == 0 else "failed",
                    "set": self.running,
                    "progress": None,
                }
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
        return {"run": run, "sets": sets, "noise": config.MEASURE_NOISE}
