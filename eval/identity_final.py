"""Run every measurement of the identity work with the final code, in order.

The identity separation changed in many steps; each report under
`eval/results/` was written at the code of its day. This module runs the
measurements again one after another, so the closing numbers all come from
one version: the privacy fuzz, the rules over made-up CVs, the tagger and
OCR measurement, the held-out set (run again, so no longer held out: it
writes a report of its own), the judgement on CVs that came as PDF, the
gate and consumption red teams, the fairness test and the demo check.

The tagger server is started before a step that needs it and stopped after
it, so it does not sit next to the OCR model. A step that fails does not
stop the rest; the exit code is 1 when any failed, and the last lines say
which.

What this does not do: start Docker services or the demo API (`task up` and
`task demo-api` must be running), seed or wipe the demo data (what is stored
there was separated by the code of the day it was added), or judge the
results: the reports are read by a person.

Run `task eval-identity-final` (needs the GPU, about an hour); `-- --list`
shows the steps, `-- --only NAME ...` runs some of them, `-- --from NAME`
resumes. The output is appended to `data/run-identity-final.txt`, which the
task removes when every step passed.
"""

import argparse
import subprocess
import sys
import time
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from src import system

ROOT = Path(__file__).parent.parent
TAGGER_PYTHON = system.venv_python(ROOT / "data" / "tagger" / ".venv")
TAGGER_SCRIPT = ROOT / "tagger" / "serve.py"
TAGGER_LOG = ROOT / "data" / "identity-final-tagger.log"
# The server prints this once it listens.
TAGGER_READY = "tagger on"
TAGGER_WAIT_SECONDS = 180


@dataclass(frozen=True)
class Step:
    """One measurement: a name, a module with its words and its needs."""

    name: str
    words: tuple[str, ...]
    needs: str
    tagger: bool = False


STEPS = (
    Step("fuzz", ("eval.privacy_fuzz", "run"), "nothing"),
    Step("fuzz-report", ("eval.privacy_fuzz", "report"), "nothing"),
    Step(
        "invariants",
        ("eval.identity_invariants", "--tagger"),
        "tagger",
        tagger=True,
    ),
    Step("hybrid-ocr", ("eval.identity_hybrid", "ocr"), "task up, GPU"),
    Step(
        "hybrid-tag",
        ("eval.identity_hybrid", "tag"),
        "tagger",
        tagger=True,
    ),
    Step("hybrid-report", ("eval.identity_hybrid", "report"), "nothing"),
    Step(
        "holdout-ocr",
        ("eval.identity_holdout", "ocr", "--again"),
        "task up, GPU",
    ),
    Step(
        "holdout-tag",
        ("eval.identity_holdout", "tag", "--again"),
        "tagger",
        tagger=True,
    ),
    Step(
        "holdout-judge",
        ("eval.identity_holdout", "judge", "--again"),
        "task up, GPU",
    ),
    Step(
        "holdout-report",
        ("eval.identity_holdout", "report", "--again"),
        "nothing",
    ),
    Step("format-pdf", ("eval.format_pdf", "run"), "task up, GPU"),
    Step("format-pdf-report", ("eval.format_pdf", "report"), "nothing"),
    Step("gate", ("eval.redteam_gate", "run"), "nothing"),
    Step("gate-report", ("eval.redteam_gate", "report"), "nothing"),
    Step("consumption", ("eval.redteam_consumption", "run"), "task up, GPU"),
    Step(
        "consumption-report",
        ("eval.redteam_consumption", "report"),
        "nothing",
    ),
    # The judge's cut of personal lines is part of the identity work.
    Step("fairness", ("eval.fairness", "--embedded"), "task up, GPU"),
    # With the flow, or the report loses its invitation and audit steps.
    Step(
        "demo-check",
        ("eval.demo", "check", "--flow"),
        "task up, task demo-api, MailDev",
    ),
)


def chosen(only: list[str] | None, start: str | None) -> list[Step]:
    """The steps to run: all, the named ones, or from one on.

    Raises:
        ValueError: If a name is not a step.
    """
    names = [s.name for s in STEPS]
    for name in [*(only or []), *([start] if start else [])]:
        if name not in names:
            raise ValueError(f"no step called {name}; see --list")
    steps = list(STEPS)
    if start:
        steps = steps[names.index(start) :]
    if only:
        steps = [s for s in steps if s.name in only]
    return steps


def start_tagger() -> subprocess.Popen:
    """Start the tagger server and wait until it listens.

    Raises:
        RuntimeError: If it stops or does not listen in time.
    """
    TAGGER_LOG.parent.mkdir(parents=True, exist_ok=True)
    with TAGGER_LOG.open("w", encoding="utf-8") as log:
        server = subprocess.Popen(
            [str(TAGGER_PYTHON), str(TAGGER_SCRIPT)],
            cwd=ROOT,
            stdout=log,
            stderr=subprocess.STDOUT,
        )
    deadline = time.monotonic() + TAGGER_WAIT_SECONDS
    while time.monotonic() < deadline:
        if TAGGER_READY in TAGGER_LOG.read_text(encoding="utf-8"):
            return server
        if server.poll() is not None:
            break
        time.sleep(1)
    server.terminate()
    raise RuntimeError(f"the tagger did not start; see {TAGGER_LOG}")


def stop(server: subprocess.Popen) -> None:
    """Stop the tagger server and wait for it."""
    server.terminate()
    server.wait(timeout=60)


def run_module(step: Step) -> int:
    """Run one step as its own process; its output joins this one."""
    return subprocess.run(
        [sys.executable, "-m", *step.words], cwd=ROOT, check=False
    ).returncode


def run_steps(
    steps: list[Step],
    run: Callable[[Step], int] = run_module,
    tagger: Callable[[], object] = start_tagger,
    stop_tagger: Callable[[object], None] = stop,
) -> list[str]:
    """Run the steps in order and return the names of those that failed."""
    failed = []
    for number, step in enumerate(steps, 1):
        print(
            f"== {step.name} ({number}/{len(steps)}, needs {step.needs}) ==",
            flush=True,
        )
        started = time.monotonic()
        server = None
        try:
            if step.tagger:
                server = tagger()
            code = run(step)
        except (RuntimeError, OSError) as error:
            print(f"{step.name}: {error}", flush=True)
            code = 1
        finally:
            if server is not None:
                stop_tagger(server)
        spent = time.monotonic() - started
        print(
            f"== {step.name} exit {code}, {spent:.0f} s ==",
            flush=True,
        )
        if code:
            failed.append(step.name)
    return failed


def main(argv: list[str] | None = None) -> int:
    """List the steps or run them."""
    cli = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    cli.add_argument("--list", action="store_true")
    cli.add_argument("--only", nargs="+")
    cli.add_argument("--from", dest="start")
    args = cli.parse_args(argv)
    steps = chosen(args.only, args.start)
    if args.list:
        for step in steps:
            print(f"{step.name:20} {' '.join(step.words)}  [{step.needs}]")
        return 0
    failed = run_steps(steps)
    print(
        f"== identity final: {len(steps) - len(failed)} of {len(steps)} "
        f"steps done; failed: {', '.join(failed) or 'none'} ==",
        flush=True,
    )
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
