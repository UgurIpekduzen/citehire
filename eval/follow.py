"""A live terminal view of a long evaluation run.

Shows, refreshed every few seconds: the evaluation processes that are
running and for how long, the processor (load and, where a sensor can
be read, temperature), the GPU (load, memory, temperature), the model
Ollama holds in memory, and the tail of what the running one
writes. A run that is alive but whose file has not changed for a while
is marked as possibly stuck: that is how a hung model call looks from
outside.

The processor's temperature comes from a sensor of the kernel (`coretemp`,
`k10temp`). WSL offers none, and the one value Windows gives without extra
software is a board zone and not the processor's own, so none is shown
there rather than a number that would reassure wrongly. The load is that of
the Linux side, not of the whole Windows machine.

It only reads: process list, load and /proc/stat, the sensors of /sys,
`nvidia-smi`, Ollama's `/api/ps` and one output file. It starts and stops
nothing and changes no file.

What a run writes is found by itself, the newest process first: the file its
output goes to, whatever its name, or, for a run in a terminal, the progress
lines it keeps in memory (`eval/progress.py`). The text of a terminal itself
cannot be read, so such a run shows its progress lines only. With nothing
running the newest `data/run-*.txt` log is shown. `task follow -- FILE`
follows one file; `--once` prints one frame and exits. GPU and Ollama rows
are left out when they cannot be read.
"""

import argparse
import json
import os
import subprocess
import sys
import time
from dataclasses import dataclass
from pathlib import Path

import httpx
from rich.console import Console, Group
from rich.live import Live
from rich.panel import Panel
from rich.table import Table
from rich.text import Text

from eval import progress

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
OLLAMA_PS = "http://127.0.0.1:11434/api/ps"
PROC_STAT = Path("/proc/stat")
HWMON = Path("/sys/class/hwmon")
# The kernel's names for a processor's own temperature sensor.
CPU_SENSORS = ("coretemp", "k10temp", "zenpower", "cpu_thermal")
# Commands that are runs worth following: every module of the evaluation.
WATCHED = ("-m eval.", "trial_predict", "src.mcp_server")
# Lines of the FastMCP banner and server logs say nothing about progress.
NOISE = (
    "INFO",
    "FastMCP",
    "gofastmcp",
    "horizon.prefect",
    "pip install",
    "with transport",
)
BOX = "│╭╰"
# Seconds without a write after which a live run is called quiet.
QUIET_AFTER = 180


@dataclass(frozen=True)
class Job:
    """A running process of an evaluation."""

    pid: int
    command: str
    seconds: float


@dataclass(frozen=True)
class Gpu:
    """What nvidia-smi reports for the first GPU."""

    name: str
    load: int
    used_mib: int
    total_mib: int
    celsius: int


def core_times(text: str) -> dict[str, tuple[int, int]]:
    """Read (busy, total) ticks of "cpu" and every core from /proc/stat.

    Idle and waiting for input or output (fields 4 and 5) are not busy.
    """
    found = {}
    for line in text.splitlines():
        name, *fields = line.split()
        if not name.startswith("cpu") or len(fields) < 4:
            continue
        ticks = [int(value) for value in fields[:8]]
        total = sum(ticks)
        found[name] = (total - sum(ticks[3:5]), total)
    return found


class CpuMeter:
    """The processor's load between one read and the next."""

    def __init__(self, stat: Path = PROC_STAT) -> None:
        """Keep the file to read; the first read has nothing to compare."""
        self.stat = stat
        self.last: dict[str, tuple[int, int]] = {}

    def read(self) -> tuple[int, int] | None:
        """Return (all cores, busiest core) in percent since the last read.

        None on the first read and when /proc/stat cannot be read.
        """
        try:
            now = core_times(self.stat.read_text())
        except (OSError, ValueError):
            return None
        before, self.last = self.last, now
        shares = {}
        for name, (busy, total) in now.items():
            if name in before and total > before[name][1]:
                spent = total - before[name][1]
                shares[name] = round(100 * (busy - before[name][0]) / spent)
        if "cpu" not in shares:
            return None
        cores = [v for k, v in shares.items() if k != "cpu"]
        return shares["cpu"], max(cores, default=shares["cpu"])


def cpu_celsius(sensors: Path = HWMON) -> int | None:
    """The hottest processor sensor reading, or None when there is none."""
    readings = []
    try:
        chips = list(sensors.iterdir())
    except OSError:
        return None
    for chip in chips:
        try:
            if (chip / "name").read_text().strip() not in CPU_SENSORS:
                continue
            for value in chip.glob("temp*_input"):
                readings.append(int(value.read_text()) / 1000)
        except (OSError, ValueError):
            continue
    return round(max(readings)) if readings else None


def cpu_row(
    load: tuple[int, int] | None,
    celsius: int | None,
    average: tuple[float, float, float],
    cores: int,
) -> str:
    """Write the processor's line of the view."""
    parts = []
    if load:
        parts.append(f"load {load[0]}% (busiest core {load[1]}%)")
    parts.append(f"1 min average {average[0]:.1f} of {cores} cores")
    parts.append(
        "temperature not readable here"
        if celsius is None
        else f"temperature {celsius} °C"
    )
    return ", ".join(parts)


def clean(lines: list[str]) -> list[str]:
    """Drop empty lines, the server banner and the server's log lines."""
    kept = []
    for line in lines:
        stripped = line.strip()
        if not stripped or stripped[0] in BOX:
            continue
        if any(word in stripped for word in NOISE):
            continue
        kept.append(line.rstrip())
    return kept


def tail(path: Path, count: int) -> list[str]:
    """Return the last cleaned lines of a file, or none if unreadable."""
    try:
        text = path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return []
    return clean(text.splitlines())[-count:]


def newest_output(folder: Path = DATA) -> Path | None:
    """Return the most recently written run log of a folder.

    Only `run-*.txt` at the top: a finished run removes its log, and the
    other text files under data/ are not runs.
    """
    files = [p for p in folder.glob("run-*.txt") if p.is_file()]
    return max(files, key=lambda p: p.stat().st_mtime, default=None)


def elapsed(entry: Path, uptime: float) -> float:
    """Return how long a process has run, from its /proc/<pid>/stat.

    The start time is field 22 of the stat line, in clock ticks since boot;
    the process name (field 2) may hold spaces, so fields are counted from
    the closing parenthesis.
    """
    stat = (entry / "stat").read_text()
    fields = stat[stat.rindex(")") + 2 :].split()
    ticks = int(fields[19])
    return uptime - ticks / os.sysconf("SC_CLK_TCK")


def arguments(command: str) -> str:
    """Return a command line without its program's path."""
    return command.split(" ", 1)[-1].strip()


def is_watched(command: str) -> bool:
    """Tell whether a command line is a python run of a watched module.

    The program itself must be python: a shell whose text only mentions the
    module (like the command that started a run) is not the run.
    """
    words = command.split()
    return (
        bool(words)
        and Path(words[0]).name.startswith("python")
        and "eval.follow" not in command
        and any(w in command for w in WATCHED)
    )


def running_jobs(proc: Path = Path("/proc")) -> list[Job]:
    """List the watched processes, longest running first."""
    try:
        uptime = float((proc / "uptime").read_text().split()[0])
    except (OSError, ValueError, IndexError):
        return []
    jobs = []
    for entry in proc.iterdir():
        if not entry.name.isdigit():
            continue
        try:
            raw = (entry / "cmdline").read_bytes()
            seconds = elapsed(entry, uptime)
        except (OSError, ValueError, IndexError):
            continue
        command = raw.replace(b"\0", b" ").decode(errors="replace").strip()
        if not is_watched(command):
            continue
        jobs.append(Job(int(entry.name), command, seconds))
    return sorted(jobs, key=lambda j: -j.seconds)


def memory_gb(used_mib: int, total_mib: int) -> str:
    """Used and total GPU memory in GB of 1024 MiB, as the card is sold."""
    return f"{used_mib / 1024:.1f}/{total_mib / 1024:.1f} GB"


def parse_gpu(text: str) -> Gpu | None:
    """Read one line of `nvidia-smi --format=csv,noheader,nounits`."""
    parts = [p.strip() for p in text.strip().splitlines()[0].split(",")]
    try:
        name, load, used, total, celsius = parts[:5]
        return Gpu(name, int(load), int(used), int(total), int(celsius))
    except (ValueError, IndexError):
        return None


def read_gpu() -> Gpu | None:
    """Ask nvidia-smi for the GPU, or None when it is not there."""
    query = "name,utilization.gpu,memory.used,memory.total,temperature.gpu"
    try:
        out = subprocess.run(
            [
                "nvidia-smi",
                f"--query-gpu={query}",
                "--format=csv,noheader,nounits",
            ],
            capture_output=True,
            text=True,
            timeout=5,
            check=True,
        ).stdout
    except (OSError, subprocess.SubprocessError):
        return None
    return parse_gpu(out) if out.strip() else None


def read_models() -> list[str]:
    """Return the models Ollama holds in memory, with their GPU share."""
    try:
        data = httpx.get(OLLAMA_PS, timeout=2).json()
    except (httpx.HTTPError, json.JSONDecodeError):
        return []
    return [
        f"{m.get('name', '?')} ({m.get('size_vram', 0) / 2**30:.1f} GB GPU)"
        for m in data.get("models", [])
    ]


def clock(seconds: float) -> str:
    """Write a duration as h:mm:ss."""
    s = int(seconds)
    return f"{s // 3600}:{s % 3600 // 60:02d}:{s % 60:02d}"


def quiet_note(jobs: list[Job], age: float | None, size: int) -> str | None:
    """Say what a live run's file tells: nothing yet, or gone quiet.

    A file that is empty is not a stuck run: some runs print only at the
    end. A file that has content and has not changed for long is.
    """
    if not jobs or age is None:
        return None
    if size == 0:
        return "no output yet (a run that prints only at its end stays empty)"
    if age > QUIET_AFTER:
        return f"alive, but the file has not changed for {clock(age)}"
    return None


def last_progress(lines: list[str]) -> str | None:
    """Return the latest progress line a run wrote, if any."""
    found = [line for line in lines if line.startswith("progress ")]
    return found[-1] if found else None


def shown_path(path: Path | None) -> str:
    """Write a path relative to the repository, or whole when outside it."""
    if path is None:
        return "-"
    full = path.resolve()
    return str(full.relative_to(ROOT) if full.is_relative_to(ROOT) else full)


def output_of(pid: int, proc: Path = Path("/proc")) -> Path | None:
    """Return the file a process writes its output to, if it is a file."""
    try:
        target = Path(os.readlink(proc / str(pid) / "fd" / "1"))
        return target if target.is_file() else None
    except OSError:
        return None


def live_source(
    jobs: list[Job], proc: Path = Path("/proc"), board: Path | None = None
) -> tuple[Path | None, str | None]:
    """Return what to read of the running jobs, and whose it is.

    The newest process first: a run that starts others (every measure one
    after the other) says less than the one working now.

    Returns:
        The file and, when it holds kept progress lines and not the run's
        own output, the words that say so.
    """
    for job in reversed(jobs):
        written = output_of(job.pid, proc)
        if written:
            return written, None
        kept = progress.board_of(job.pid, board)
        if kept.is_file():
            name = job.command.split("-m ", 1)[-1].split()[0]
            return kept, f"progress of {name}, which writes to a terminal"
    return None, None


def render(
    path: Path | None, lines: int, meter: CpuMeter | None = None
) -> Group:
    """Build one frame of the view."""
    jobs = running_jobs()
    whose = None
    if path is None:
        if jobs:
            path, whose = live_source(jobs)
        else:
            path = newest_output()
    age = (
        time.time() - path.stat().st_mtime if path and path.exists() else None
    )
    status = Table.grid(padding=(0, 2))
    if jobs:
        for job in jobs:
            status.add_row(
                f"[green]running[/] {clock(job.seconds)}",
                arguments(job.command)[:90],
            )
    else:
        status.add_row("[dim]no evaluation process is running[/]", "")
    status.add_row(
        "CPU",
        cpu_row(
            meter.read() if meter else None,
            cpu_celsius(),
            os.getloadavg(),
            os.cpu_count() or 1,
        ),
    )
    gpu = read_gpu()
    if gpu:
        status.add_row(
            "GPU",
            f"{gpu.name}  load {gpu.load}%  memory "
            f"{memory_gb(gpu.used_mib, gpu.total_mib)}  {gpu.celsius} °C",
        )
    for model in read_models():
        status.add_row("model", model)
    shown = tail(path, 400) if path else []
    latest = last_progress(shown)
    if latest:
        status.add_row("[cyan]progress[/]", latest.removeprefix("progress "))
    size = path.stat().st_size if path and path.exists() else 0
    note = quiet_note(jobs, age, size)
    if note:
        status.add_row("[yellow]quiet[/]", note)
    nothing = (
        "writes to a terminal and has reported no progress yet"
        if jobs
        else "(no output file)"
    )
    body = Text("\n".join(shown[-lines:]) if path else nothing)
    where = whose or shown_path(path)
    if age is not None:
        where += f"  (written {clock(age)} ago)"
    return Group(
        Panel(status, title=time.strftime("%H:%M:%S"), border_style="blue"),
        Panel(body, title=where, border_style="dim"),
    )


def main(argv: list[str] | None = None) -> int:
    """Follow a run until interrupted with Ctrl+C."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("path", nargs="?", type=Path)
    parser.add_argument("--lines", type=int, default=25)
    parser.add_argument("--interval", type=float, default=2.0)
    parser.add_argument("--once", action="store_true")
    args = parser.parse_args(argv)
    console = Console()
    # The load is the change between two reads, so a meter lives for the run.
    meter = CpuMeter()
    if args.once:
        meter.read()
        time.sleep(0.5)
        console.print(render(args.path, args.lines, meter))
        return 0
    try:
        with Live(console=console, refresh_per_second=4, screen=True) as live:
            while True:
                live.update(render(args.path, args.lines, meter))
                time.sleep(args.interval)
    except KeyboardInterrupt:
        return 0


if __name__ == "__main__":
    sys.exit(main())
