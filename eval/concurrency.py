"""Several ranking requests at once against the one model server.

The model server answers the requests of the application, and a person may
start a ranking while another is still running. This measures what happens
then: for 1, 2, 4 and 8 rankings started together, the seconds each one
takes, the highest GPU memory seen, how many times the language model was
loaded again and whether a request failed. It does this with the server set
to serve 1, 2 and 4 requests at a time (`OLLAMA_NUM_PARALLEL`), to see what
a slot costs in memory and whether it buys any time.

A request is a ranking of a pool of three CVs of one posting, made by
`ranking.rank_pool` as the API does, with the shipped judge. The postings
are the made ones of `ranking_extra`, one for each request, so no two
requests share a prompt prefix.

What this does not do: it does not go through the HTTP API (the lock and the
route add nothing the model server can see), it does not send more requests
than there are slots in the queue (`OLLAMA_MAX_QUEUE`, 512; a request past
it is refused by the server, which `tests/test_ollama.py` locks as an error
without a model), and it measures this machine and this Ollama version only.

Each setting needs the server started with its override file (see
`SETTINGS`), so `run --setting NAME` checks the server's start-up line and
stops when it does not match. Run it for each setting, then `report`.
"""

import argparse
import json
import re
import statistics
import subprocess
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import config
from eval import progress, ranking_extra, vram_budget
from src.knowledge import job_posting, ranking
from src.knowledge.ranking import Candidate

RESULTS = Path(__file__).parent / "results"
RUNS_PATH = RESULTS / "concurrency.json"
REPORT_PATH = RESULTS / "concurrency.md"
CONTAINER = "citehire-ollama-1"
# The server setting of each run: how many requests it serves at once.
SETTINGS = {"parallel_1": 1, "parallel_2": 2, "parallel_4": 4}
# How many rankings are started together.
LEVELS = (1, 2, 4, 8)
# CVs of a pool: short, so the whole trial stays near twenty minutes.
POOL = 3
# Seconds between two reads of the GPU memory while requests run.
SAMPLE_SECONDS = 0.5


def logs() -> str:
    """Return everything the server container has logged."""
    out = subprocess.run(
        ["docker", "logs", CONTAINER], capture_output=True, text=True
    )
    return out.stdout + out.stderr


def last_start(text: str) -> str:
    """Return the log from the last start of the server."""
    at = text.rfind("server config")
    return text[text.rfind("\n", 0, at) + 1 :] if at >= 0 else text


def config_value(line: str, name: str) -> str:
    """Read one setting from the server's start-up line."""
    found = re.search(rf"\b{name}:(\S*)", line)
    return found.group(1) if found else ""


def server_parallel() -> int:
    """Return the parallel setting the server started with."""
    started = last_start(logs())
    line = next((x for x in started.splitlines() if "server config" in x), "")
    value = config_value(line, "OLLAMA_NUM_PARALLEL")
    return int(value) if value.isdigit() else 0


def loads() -> int:
    """Count the starts of the model runner since the server started."""
    return last_start(logs()).count("llama runner started")


class Sampler(threading.Thread):
    """Reads the GPU memory and the loaded models while requests run."""

    def __init__(self) -> None:
        """Start with nothing read and the stop flag down."""
        super().__init__(daemon=True)
        self.stop_flag = threading.Event()
        self.peak = 0
        self.models: set[str] = set()

    def run(self) -> None:
        """Read until stopped; a failed read is skipped, not fatal."""
        while not self.stop_flag.is_set():
            try:
                self.peak = max(self.peak, vram_budget.gpu_used_mib())
                self.models |= {m["model"] for m in vram_budget.loaded()}
            except (OSError, subprocess.CalledProcessError, ValueError):
                pass
            self.stop_flag.wait(SAMPLE_SECONDS)


def requirements_of(posting: str) -> list:
    """Extract the requirements of a posting, as an upload does."""
    return job_posting.extract(posting).requirements


def one_request(unit: dict) -> dict:
    """Rank one pool and return the seconds and the error, if any."""
    started = time.monotonic()
    error = None
    try:
        ranking.rank_pool(
            unit["posting"],
            unit["requirements"],
            [Candidate(f"C-{n}", cv) for n, cv in enumerate(unit["cvs"])],
        )
    except Exception as failure:
        error = f"{type(failure).__name__}: {str(failure)[:100]}"
    return {"seconds": time.monotonic() - started, "error": error}


def units(count: int) -> list[dict]:
    """Make the units of the trial: one posting each, with its pool."""
    out = []
    for example in ranking_extra.make()[:count]:
        out.append(
            {
                "posting": example.posting_text,
                "cvs": [c.cv_text or "" for c in example.candidates[:POOL]],
            }
        )
    return out


def run_level(level: int, prepared: list[dict]) -> dict:
    """Start `level` rankings together and measure them."""
    loaded_before = loads()
    sampler = Sampler()
    sampler.start()
    started = time.monotonic()
    with ThreadPoolExecutor(max_workers=level) as pool:
        answers = list(pool.map(one_request, prepared[:level]))
    wall = time.monotonic() - started
    sampler.stop_flag.set()
    sampler.join()
    seconds = [a["seconds"] for a in answers]
    return {
        "level": level,
        "wall": wall,
        "mean": statistics.mean(seconds),
        "slowest": max(seconds),
        "errors": [a["error"] for a in answers if a["error"]],
        "peak_mib": sampler.peak,
        "models": sorted(sampler.models),
        "reloads": loads() - loaded_before,
    }


def load_runs() -> dict:
    """Read the settings kept so far."""
    if RUNS_PATH.exists():
        return json.loads(RUNS_PATH.read_text(encoding="utf-8"))
    return {}


def save(runs: dict) -> None:
    """Keep the runs on disk."""
    RUNS_PATH.write_text(
        json.dumps(runs, ensure_ascii=False, indent=1), encoding="utf-8"
    )


def run(name: str) -> int:
    """Measure one setting; the server must already run with it."""
    wanted = SETTINGS[name]
    if server_parallel() != wanted:
        print(f"the server does not run with parallel {wanted}: restart it")
        return 2
    runs = load_runs()
    unit: dict = {"parallel": wanted, "pool": POOL}
    vram_budget.unload_all()
    unit["vram_llm"] = vram_budget.measure_load(config.LLM_MODEL, 8192)
    print(
        f"{name}: model {unit['vram_llm']['vram_mib']:.0f} MiB, "
        f"window {unit['vram_llm']['context']}",
        flush=True,
    )
    prepared = units(max(LEVELS))
    for item in prepared:
        item["requirements"] = requirements_of(item["posting"])
    unit["levels"] = []
    started = time.monotonic()
    for done, level in enumerate(LEVELS, 1):
        result = run_level(level, prepared)
        unit["levels"].append(result)
        runs[name] = unit
        save(runs)
        print(
            f"  {level} together: {result['wall']:.0f} s in all, "
            f"{result['mean']:.0f} s each, peak {result['peak_mib']} MiB, "
            f"reloads {result['reloads']}, errors {len(result['errors'])}",
            flush=True,
        )
        progress.show(name, done, len(LEVELS), started)
    return 0


def table(unit: dict) -> list[str]:
    """Write the rows of one setting's levels."""
    rows = [
        "| Together | Seconds in all | Seconds each | Slowest | "
        "Peak GPU MiB | Reloads | Errors |",
        "|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for r in unit["levels"]:
        rows.append(
            f"| {r['level']} | {r['wall']:.0f} | {r['mean']:.0f} | "
            f"{r['slowest']:.0f} | {r['peak_mib']} | {r['reloads']} | "
            f"{len(r['errors'])} |"
        )
    return rows


def verdicts(runs: dict) -> list[str]:
    """Read the numbers with a rule written before the run."""
    one = runs.get("parallel_1")
    if not one:
        return ["No run of the plain setting yet."]
    out = []
    base = {r["level"]: r for r in one["levels"]}
    reloads = sum(r["reloads"] for r in one["levels"])
    failed = any(r["errors"] for r in one["levels"])
    out.append(
        f"Parallel 1: {'a request failed' if failed else 'no request failed'}"
        f", {reloads} reloads of the model in all."
    )
    for name in ("parallel_2", "parallel_4"):
        other = runs.get(name)
        if not other:
            continue
        for r in other["levels"]:
            before = base[r["level"]]["wall"]
            gain = 1 - r["wall"] / before
            more = r["peak_mib"] - base[r["level"]]["peak_mib"]
            out.append(
                f"{name}, {r['level']} together: {gain:+.0%} of the time of "
                f"parallel 1, peak {more:+d} MiB."
            )
    return out


READING: list[str] = [
    "Reading (2026-12-18, one run of each setting after a restart):",
    "- One slot stays. A slot takes its own KV cache: the language model "
    "grows from 6308 to 7484 MiB with two and 9812 MiB with four, and the "
    "peak GPU memory from about 6.9 to 8.1 and 10.4 GiB of 12.",
    "- A single ranking takes 11 s at every setting, so a slot buys "
    "nothing alone. Together, eight rankings take 71 s with one slot, 47 "
    "with two and 37 with four.",
    "- With one slot the requests wait in the server's queue and all of "
    "them were answered: no error and no reload of the model at 1, 2, 4 "
    "and 8 together. The queue holds 512 (`OLLAMA_MAX_QUEUE`), a request "
    "past it is refused with HTTP 503 and a wait past the client's 300 "
    "seconds ends in a timeout. Both are one `OllamaError` and a 503 of "
    "the API; `tests/test_ollama.py` locks that without a model.",
    "- Limits: rankings go through `ranking.rank_pool`, not through the "
    "HTTP API; pools of three CVs; one run a setting; the queue limit "
    "itself was not filled on the real server; whether answers differ "
    "between one and several slots was not measured.",
]


def report() -> str:
    """Write the report of every setting kept."""
    runs = load_runs()
    lines = [
        "# Requests at the same time",
        "",
        "Rankings of a pool of three CVs started together against one "
        "model server, with the server serving 1, 2 and 4 requests at a "
        "time (`eval/concurrency.py`, "
        "`uv run python -m eval.concurrency run --setting NAME`).",
        "",
    ]
    for name, unit in runs.items():
        lines += [
            f"## {name}",
            "",
            f"The language model takes {unit['vram_llm']['vram_mib']:.0f} MiB "
            f"with a window of {unit['vram_llm']['context']} tokens.",
            "",
            *table(unit),
            "",
        ]
        for r in unit["levels"]:
            for error in r["errors"]:
                lines.append(f"- {r['level']} together: {error}")
        lines.append("")
    lines += ["## Reading", "", *[f"- {v}" for v in verdicts(runs)]]
    lines += ["", *READING, ""]
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    """Run one setting or write the report."""
    cli = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    cli.add_argument("command", choices=("run", "report"))
    cli.add_argument("--setting", choices=list(SETTINGS))
    args = cli.parse_args(argv)
    if args.command == "run":
        if not args.setting:
            cli.error("run needs --setting")
        return run(args.setting)
    REPORT_PATH.write_text(report(), encoding="utf-8")
    print(f"wrote {REPORT_PATH}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
