import io
import os
from pathlib import Path

import pytest
from rich.console import Console

from eval import follow, progress
from src import system

pytestmark = pytest.mark.skipif(
    system.WINDOWS, reason="the view of running work reads /proc"
)


def test_the_banner_and_server_logs_are_dropped() -> None:
    lines = [
        "╭──────╮",
        "│ FastMCP 4.1.7 │",
        "[11/11/26 18:44:43] INFO     Starting MCP server",
        "",
        "question-002: expected unknown",
        "right reply: 12 of 15",
    ]
    assert follow.clean(lines) == [
        "question-002: expected unknown",
        "right reply: 12 of 15",
    ]


def test_the_tail_keeps_the_last_cleaned_lines(tmp_path: Path) -> None:
    path = tmp_path / "out.txt"
    path.write_text("\n".join(f"line {i}" for i in range(10)))
    assert follow.tail(path, 3) == ["line 7", "line 8", "line 9"]
    assert follow.tail(tmp_path / "missing.txt", 3) == []


def test_the_gpu_line_is_read() -> None:
    gpu = follow.parse_gpu("NVIDIA GeForce RTX 3060, 37, 8123, 12288, 61\n")
    assert gpu == follow.Gpu("NVIDIA GeForce RTX 3060", 37, 8123, 12288, 61)
    assert follow.parse_gpu("not a gpu line") is None


def fake_process(root: Path, pid: int, command: bytes, ticks: int) -> None:
    """Write the two /proc files the view reads for one process."""
    folder = root / str(pid)
    folder.mkdir()
    (folder / "cmdline").write_bytes(command)
    # Fields 1 and 2, then 3 to 21, then starttime (field 22).
    after_name = " ".join(["S"] + ["0"] * 18 + [str(ticks)] + ["0"] * 5)
    (folder / "stat").write_text(f"{pid} (py thon) {after_name}")


def test_only_watched_processes_are_listed_with_their_run_time(
    tmp_path: Path,
) -> None:
    tick = os.sysconf("SC_CLK_TCK")
    (tmp_path / "uptime").write_text("1000.0 900.0")
    fake_process(
        tmp_path,
        11,
        b"python\0-m\0eval.run_agent\0--level\0critic",
        910 * tick,
    )
    fake_process(tmp_path, 12, b"python\0-m\0http.server", 100 * tick)
    fake_process(tmp_path, 13, b"bash\0-c\0eval.run_agent", 100 * tick)
    (tmp_path / "self").mkdir()
    jobs = follow.running_jobs(tmp_path)
    assert [j.pid for j in jobs] == [11]
    assert "eval.run_agent --level critic" in jobs[0].command
    assert round(jobs[0].seconds) == 90


def test_a_live_run_is_quiet_only_when_its_file_has_content() -> None:
    job = follow.Job(1, "python -m eval.run_agent", 600)
    assert follow.quiet_note([job], 30, 500) is None
    assert "not changed" in follow.quiet_note([job], 400, 500)
    assert "no output yet" in follow.quiet_note([job], 400, 0)
    assert follow.quiet_note([], 400, 500) is None
    assert follow.quiet_note([job], None, 0) is None


def test_the_latest_progress_line_is_found() -> None:
    lines = [
        "progress cards: 1/13, 0:00:40 spent",
        "x",
        "progress cards: 2/13",
    ]
    assert follow.last_progress(lines) == "progress cards: 2/13"
    assert follow.last_progress(["x"]) is None


def test_a_duration_is_written_as_hours_minutes_seconds() -> None:
    assert follow.clock(3725) == "1:02:05"


def test_a_shell_that_only_mentions_a_run_is_not_the_run() -> None:
    assert follow.is_watched("/x/.venv/bin/python3 -m eval.run_card")
    assert follow.is_watched("python -m eval.run_agent --level critic")
    assert not follow.is_watched("/bin/bash -c python -m eval.run_agent")
    assert not follow.is_watched("")


def test_a_path_outside_the_repository_is_shown_whole(
    tmp_path: Path,
) -> None:
    outside = tmp_path / "run.txt"
    assert follow.shown_path(outside) == str(outside.resolve())
    assert follow.shown_path(None) == "-"
    assert follow.shown_path(follow.ROOT / "eval" / "x.txt") == "eval/x.txt"


def stat_text(*cpus: tuple[int, int]) -> str:
    """A /proc/stat with a total line and one line a core: (busy, idle)."""
    total = [sum(c[0] for c in cpus), sum(c[1] for c in cpus)]
    rows = [("cpu", *total)] + [(f"cpu{n}", *c) for n, c in enumerate(cpus)]
    lines = [f"{name} {busy} 0 0 {idle} 0 0 0 0" for name, busy, idle in rows]
    return "\n".join(lines) + "\nintr 12 34\n"


def test_the_cpu_load_is_the_change_between_two_reads(tmp_path: Path) -> None:
    """All cores together, and the busiest one."""
    stat = tmp_path / "stat"
    stat.write_text(stat_text((100, 100), (100, 100)))
    meter = follow.CpuMeter(stat)
    assert meter.read() is None
    # Since the last read: core 0 fully busy, core 1 idle.
    stat.write_text(stat_text((200, 100), (100, 200)))
    assert meter.read() == (50, 100)


def test_a_cpu_load_that_cannot_be_read_is_left_out(tmp_path: Path) -> None:
    meter = follow.CpuMeter(tmp_path / "none")
    assert meter.read() is None and meter.read() is None


def test_the_cpu_temperature_is_read_from_its_sensor(tmp_path: Path) -> None:
    """A processor's sensor, the hottest of its readings, in degrees."""
    chip = tmp_path / "hwmon0"
    chip.mkdir()
    (chip / "name").write_text("coretemp\n")
    (chip / "temp1_input").write_text("61000\n")
    (chip / "temp2_input").write_text("73500\n")
    other = tmp_path / "hwmon1"
    other.mkdir()
    (other / "name").write_text("nvme\n")
    (other / "temp1_input").write_text("99000\n")
    assert follow.cpu_celsius(tmp_path) == 74


def test_no_processor_sensor_gives_no_temperature(tmp_path: Path) -> None:
    """WSL offers none: nothing is made up in its place."""
    assert follow.cpu_celsius(tmp_path) is None
    assert follow.cpu_celsius(tmp_path / "none") is None


def test_the_cpu_row_says_when_heat_is_unknown() -> None:
    row = follow.cpu_row((35, 98), None, (3.21, 2.5, 1.0), 20)
    assert row == (
        "load 35% (busiest core 98%), 1 min average 3.2 of 20 cores, "
        "temperature not readable here"
    )
    assert follow.cpu_row(None, 71, (0.1, 0, 0), 8).endswith(" 71 °C")


def test_gpu_memory_is_written_in_gb() -> None:
    """nvidia-smi counts MiB; the card's "12 GB" is 12288 of them."""
    assert follow.memory_gb(9892, 12288) == "9.7/12.0 GB"


def job(pid: int, command: str = "python -m eval.run_matching") -> follow.Job:
    return follow.Job(pid, command, 10.0)


def fake_output(proc: Path, pid: int, target: Path) -> None:
    (proc / str(pid) / "fd").mkdir(parents=True)
    (proc / str(pid) / "fd" / "1").symlink_to(target)


def test_the_file_a_run_writes_is_found(tmp_path: Path) -> None:
    log = tmp_path / "anything.log"
    log.write_text("x")
    fake_output(tmp_path / "proc", 7, log)
    found = follow.live_source([job(7)], tmp_path / "proc", tmp_path)
    assert found == (log, None)


def test_a_terminal_run_shows_its_kept_progress(tmp_path: Path) -> None:
    fake_output(tmp_path / "proc", 7, tmp_path / "no-such-terminal")
    progress.board_of(7, tmp_path).write_text("progress a: 1/2")
    path, whose = follow.live_source([job(7)], tmp_path / "proc", tmp_path)
    assert path == progress.board_of(7, tmp_path)
    assert "eval.run_matching" in whose


def test_the_newest_run_is_read_first(tmp_path: Path) -> None:
    for pid in (1, 2):
        (tmp_path / f"{pid}.log").write_text("x")
        fake_output(tmp_path / "proc", pid, tmp_path / f"{pid}.log")
    jobs = [job(1), job(2)]
    found = follow.live_source(jobs, tmp_path / "proc", tmp_path)
    assert found[0] == tmp_path / "2.log"


def test_the_view_is_not_one_of_the_runs() -> None:
    assert not follow.is_watched("python -m eval.follow")
    assert follow.is_watched("python -m eval.posting_styles")


def test_progress_is_kept_for_the_owner_only(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(progress, "BOARD", tmp_path)
    monkeypatch.setattr(progress, "KEPT", type(progress.KEPT)(maxlen=2))
    for done in (1, 2, 3):
        progress.show("pool", done, 3, 0.0)
    kept = progress.board_of(os.getpid())
    assert kept.stat().st_mode & 0o077 == 0
    assert len(kept.read_text().splitlines()) == 2
    progress.remove(kept)
    assert not kept.exists()


def test_nothing_running_shows_no_file(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """An old log would pass for the state of now."""
    monkeypatch.setattr(follow, "running_jobs", list)
    monkeypatch.setattr(follow, "read_gpu", lambda: None)
    monkeypatch.setattr(follow, "read_models", list)
    console = Console(width=120, record=True, file=io.StringIO())
    console.print(follow.render(None, 5))
    shown = console.export_text()
    assert "nothing to show until a run starts" in shown
    assert "data/" not in shown


def test_the_program_is_left_off_the_shown_command() -> None:
    shown = follow.arguments("/x/.venv/bin/python3 -m eval.fairness --x")
    assert shown == "-m eval.fairness --x"


def test_a_test_suite_run_is_watched() -> None:
    """A pytest run is followed; the shell that started it is not."""
    assert follow.is_watched("/w/.venv/bin/python /w/.venv/bin/pytest -q")
    assert follow.is_watched("python -m pytest tests/")
    assert not follow.is_watched("uv run pytest -q")
