"""Tests for starting the extraction measures from the System page."""

import json
import subprocess
import sys
from pathlib import Path

import pytest

import config
from eval import check_history, measure_history
from src import model_busy, system
from src.api import measure_runs as mr


class Process:
    """A stand-in for a started process with a chosen exit code."""

    def __init__(self, code: int | None, pid: int = 4242) -> None:
        """Keep the code `poll` gives; None means still running."""
        self.code = code
        self.pid = pid
        self.ended = False

    def poll(self) -> int | None:
        """Return the exit code, or None while it runs."""
        return -15 if self.ended else self.code

    def terminate(self) -> None:
        """Note that the process was told to end."""
        self.ended = True


class Launcher:
    """Record what was started and give a process back."""

    def __init__(self, code: int | None = None) -> None:
        """Start with nothing launched."""
        self.code = code
        self.calls: list[tuple[list[str], dict[str, str]]] = []

    def __call__(self, argv: list[str], log: Path, env: dict[str, str]):
        """Note the call and return a stand-in process."""
        self.calls.append((argv, env))
        return Process(self.code)


def measurer(tmp_path: Path, launcher: Launcher) -> mr.Measurer:
    """Return a measurer over files in a temporary folder.

    Every process number counts as alive, so a lock stays a lock.
    """
    return mr.Measurer(
        history=tmp_path / "h.jsonl",
        log=tmp_path / "run.txt",
        launch=launcher,
        environ={"PATH": "/bin", "EVAL_OPENAI_API_KEY": "secret"},
        activity=mr.Activity(model_busy.Marks(tmp_path / "busy.lock")),
        lock=mr.Lock(tmp_path / "run.lock", is_alive=lambda pid: True),
    )


def run_line(name: str, precision: float, recall: float, groups=()) -> dict:
    """Return one history line the way the measures write it."""
    return {
        "when": "2026-12-07T10:00:00+00:00",
        "set": name,
        "commit": "abc",
        "postings": 1,
        "repeat": 1,
        "precision": precision,
        "recall": recall,
        "importance": 1.0,
        "years": 1.0,
        "seconds": 1.0,
        "groups": list(groups),
    }


def test_start_runs_a_set_without_cloud_keys(tmp_path: Path) -> None:
    """The child gets no cloud key and the history file to write."""
    launcher = Launcher()
    measurer(tmp_path, launcher).start("dev")
    argv, env = launcher.calls[0]
    assert "eval.run_extraction" in argv
    assert argv[-2:] == ["--history", str(tmp_path / "h.jsonl")]
    assert "EVAL_OPENAI_API_KEY" not in env


def test_a_second_start_waits_for_the_first(tmp_path: Path) -> None:
    """One measure at a time."""
    runner = measurer(tmp_path, Launcher())
    runner.start("dev")
    with pytest.raises(mr.NotStartedError) as refused:
        runner.start("layouts")
    assert refused.value.code == "running"


def test_a_finished_run_lets_the_next_start(tmp_path: Path) -> None:
    """After the process ended another set may start."""
    runner = measurer(tmp_path, Launcher(code=0))
    runner.start("dev")
    runner.start("layouts")
    assert runner.state()["run"]["set"] == "layouts"


def test_a_ranking_in_progress_refuses_a_start(tmp_path: Path) -> None:
    """A request that uses the model keeps a measure from starting."""
    launcher = Launcher()
    runner = measurer(tmp_path, launcher)
    with runner.activity.hold(), pytest.raises(mr.NotStartedError) as refused:
        runner.start("dev")
    assert refused.value.code == "busy"
    assert launcher.calls == []


def test_no_model_refuses_a_start(tmp_path: Path) -> None:
    """A measure does not start while the language model is not there."""
    launcher = Launcher()
    runner = measurer(tmp_path, launcher)
    runner.ready = lambda: False
    with pytest.raises(mr.NotStartedError) as refused:
        runner.start("dev")
    assert refused.value.code == "model"
    assert launcher.calls == []
    assert runner.state()["model_ready"] is False
    runner.ready = lambda: True
    runner.start("dev")
    assert len(launcher.calls) == 1


def test_a_running_measure_does_not_ask_the_model(tmp_path: Path) -> None:
    """While a run goes on the model is known to be there."""
    runner = measurer(tmp_path, Launcher())
    runner.start("dev")
    runner.ready = lambda: False
    assert runner.state()["model_ready"] is True


@pytest.mark.parametrize(
    ("tags", "answer"),
    [
        ({"models": [{"name": config.LLM_MODEL}]}, True),
        ({"models": [{"name": "other:1b"}]}, False),
        ({"models": []}, False),
    ],
)
def test_the_model_is_ready_when_it_is_listed(
    monkeypatch, tags: dict, answer: bool
) -> None:
    """The language model counts only when the server lists it."""
    monkeypatch.setattr(mr.health, "get_json", lambda path: tags)
    assert mr.model_ready() is answer


def silent_server(path: str) -> dict:
    """Stand in for a model server that does not answer."""
    raise OSError("no answer")


def test_a_silent_model_server_is_not_ready(monkeypatch) -> None:
    """A server that does not answer is a model that is not there."""
    monkeypatch.setattr(mr.health, "get_json", silent_server)
    assert mr.model_ready() is False


def test_a_set_with_no_file_is_missing(tmp_path: Path, monkeypatch) -> None:
    """The real postings are not there on a machine that lacks them."""
    spec = mr.Spec("real", ("-m", "x"), tmp_path / "none.jsonl")
    monkeypatch.setitem(mr.SPECS, "real", spec)
    with pytest.raises(mr.NotStartedError) as refused:
        measurer(tmp_path, Launcher()).start("real")
    assert refused.value.code == "missing"


def test_state_reads_the_progress_line(tmp_path: Path) -> None:
    """The last progress line of the log gives done, total and time left."""
    runner = measurer(tmp_path, Launcher())
    runner.start("dev")
    (tmp_path / "run.txt").write_text(
        "progress extraction: 2/9, 0:00:10 spent, about 0:00:35 left\n"
        "progress extraction: 3/9, 0:00:15 spent, about 0:00:30 left\n",
        encoding="utf-8",
    )
    run = runner.state()["run"]
    assert run["progress"] == {
        "done": 3,
        "total": 9,
        "left": "0:00:30",
        "waiting": False,
    }


def test_a_failed_process_is_failed(tmp_path: Path) -> None:
    """A non-zero exit code shows as failed."""
    runner = measurer(tmp_path, Launcher(code=1))
    runner.start("dev")
    assert runner.state()["run"]["state"] == "failed"


def test_state_names_what_moved(tmp_path: Path) -> None:
    """A group that moved past the spread is listed, a small move is not."""
    first = run_line(
        "trends",
        0.9,
        0.9,
        [
            {"name": "faq", "extractions": 3, "precision": 0.9, "recall": 0.9},
            {
                "name": "story",
                "extractions": 3,
                "precision": 0.9,
                "recall": 0.9,
            },
        ],
    )
    last = run_line(
        "trends",
        0.9,
        0.89,
        [
            {"name": "faq", "extractions": 3, "precision": 0.9, "recall": 0.6},
            {
                "name": "story",
                "extractions": 3,
                "precision": 0.91,
                "recall": 0.9,
            },
        ],
    )
    (tmp_path / "h.jsonl").write_text(
        "\n".join(json.dumps(x) for x in (first, last)) + '\n{"cut',
        encoding="utf-8",
    )
    sets = {
        s["name"]: s for s in measurer(tmp_path, Launcher()).state()["sets"]
    }
    moves = {(m["group"], m["metric"]) for m in sets["trends"]["moved"]}
    assert moves == {("faq", "recall")}
    assert sets["dev"]["runs"] == []


def test_the_noise_matches_the_measures() -> None:
    """The page and the reports call the same size of change a spread."""
    assert config.MEASURE_NOISE == measure_history.NOISE


def test_the_api_needs_the_token(tmp_path: Path) -> None:
    """Reading the history and starting a measure both need the token."""
    from tests.test_api_m2 import AUTH, Env

    launcher = Launcher()
    env = Env(tmp_path, measures=measurer(tmp_path, launcher))
    with env.client:
        assert env.client.get("/measures").status_code == 401
        assert env.client.post("/measures/dev/start").status_code == 401
        started = env.client.post("/measures/dev/start", headers=AUTH)
        again = env.client.post("/measures/layouts/start", headers=AUTH)
        read = env.client.get("/measures", headers=AUTH)
    env.store.close()
    assert started.status_code == 200
    assert again.status_code == 409
    assert again.json()["detail"] == "running"
    assert read.json()["run"]["state"] == "running"
    assert len(launcher.calls) == 1


def test_the_api_takes_no_other_set(tmp_path: Path) -> None:
    """A name that is not one of the sets is refused, not run."""
    from tests.test_api_m2 import AUTH, Env

    launcher = Launcher()
    env = Env(tmp_path, measures=measurer(tmp_path, launcher))
    with env.client:
        reply = env.client.post("/measures/rm-rf/start", headers=AUTH)
    env.store.close()
    assert reply.status_code == 422
    assert launcher.calls == []


def test_one_start_measures_every_set(tmp_path: Path) -> None:
    """`all` starts the run of every set, with no cloud key."""
    launcher = Launcher()
    runner = measurer(tmp_path, launcher)
    runner.start("all")
    argv, env = launcher.calls[0]
    assert argv[1:3] == ["-m", "eval.measure_all"]
    assert "EVAL_OPENAI_API_KEY" not in env
    assert runner.state()["run"]["set"] == "all"


def test_a_run_may_take_the_lock_made_for_it(tmp_path: Path) -> None:
    """The run of every set is not refused by the lock the API wrote."""
    lock = mr.Lock(tmp_path / "l.lock", is_alive=lambda pid: True)
    assert lock.take(5, "all")
    assert lock.take(5, "all")
    assert not lock.take(6, "all")


def test_a_run_of_all_names_the_set_it_is_on(tmp_path: Path) -> None:
    """The numbers are of the set measured now, not of the ones done."""
    runner = measurer(tmp_path, Launcher())
    runner.start("all")
    log = tmp_path / "run.txt"
    log.write_text(
        "progress sets: 0/5, 0:00:00 spent, about 0:00:00 left\n"
        "dev: started\n"
        "progress extraction: 9/9, 0:00:30 spent, about 0:00:00 left\n"
        "progress sets: 1/5, 0:00:30 spent, about 0:02:00 left\n"
        "general: started\n",
        encoding="utf-8",
    )
    assert runner.state()["run"]["progress"] is None
    with log.open("a", encoding="utf-8") as out:
        out.write(
            "progress extraction: 2/8, 0:00:10 spent, about 0:00:30 left\n"
        )
    progress = runner.state()["run"]["progress"]
    assert (progress["current"], progress["index"], progress["sets"]) == (
        "general",
        2,
        5,
    )
    assert (progress["done"], progress["total"]) == (2, 8)


def test_the_progress_says_when_the_measure_waits(tmp_path: Path) -> None:
    """A last line that starts with `waiting:` shows as waiting."""
    runner = measurer(tmp_path, Launcher())
    runner.start("dev")
    (tmp_path / "run.txt").write_text(
        "progress extraction: 3/9, 0:00:15 spent, about 0:00:30 left\n"
        "waiting: a person's request is using the model\n",
        encoding="utf-8",
    )
    assert runner.state()["run"]["progress"]["waiting"] is True


def test_a_lock_of_another_start_refuses_a_start(tmp_path: Path) -> None:
    """A measure this object never started still holds the lock."""
    launcher = Launcher()
    runner = measurer(tmp_path, launcher)
    assert runner.claim.take(777, "all")
    with pytest.raises(mr.NotStartedError) as refused:
        runner.start("dev")
    assert refused.value.code == "running"
    assert runner.state()["run"] == {
        "state": "running",
        "set": "all",
        "progress": None,
    }
    assert launcher.calls == []


def test_a_stale_lock_is_not_a_lock(tmp_path: Path) -> None:
    """The number of a process that is gone frees the lock."""
    lock = mr.Lock(tmp_path / "l.lock", is_alive=lambda pid: False)
    assert lock.take(777, "dev")
    assert lock.holder() is None
    assert lock.take(888, "dev")


def test_a_reused_number_is_not_the_holder(tmp_path: Path) -> None:
    """Stop must not signal a process that only has the old number."""
    stranger = subprocess.Popen(
        [sys.executable, "-c", "import time; time.sleep(30)"]
    )
    runner = measurer(tmp_path, Launcher())
    runner.claim = mr.Lock(tmp_path / "run.lock")
    try:
        runner.claim.path.write_text(
            json.dumps({"pid": stranger.pid, "set": "dev", "born": "x:1"}),
            encoding="utf-8",
        )
        runner.stop()
        assert runner.state()["run"]["state"] == "idle"
        assert stranger.poll() is None
    finally:
        stranger.kill()
        stranger.wait()


@pytest.mark.parametrize("pid", [0, -1])
def test_a_group_number_is_not_a_holder(tmp_path: Path, pid: int) -> None:
    """`os.kill` reads these as many processes, so they are never kept."""
    lock = mr.Lock(tmp_path / "l.lock", is_alive=lambda _: True)
    lock.path.write_text(
        json.dumps({"pid": pid, "set": "dev", "born": system.born(pid)}),
        encoding="utf-8",
    )
    assert lock.holder() is None


def test_a_lock_is_taken_by_one(tmp_path: Path) -> None:
    """A second take while the first holder lives is refused."""
    lock = mr.Lock(tmp_path / "l.lock", is_alive=lambda pid: True)
    assert lock.take(1, "dev")
    assert not lock.take(2, "layouts")
    lock.release(2)
    assert lock.holder() == {"pid": 1, "set": "dev"}
    lock.release(1)
    assert lock.holder() is None


def test_stop_ends_the_running_measure(tmp_path: Path) -> None:
    """A stopped run shows as stopped and frees the next start."""
    runner = measurer(tmp_path, Launcher())
    runner.start("dev")
    runner.stop()
    assert runner.state()["run"]["state"] == "stopped"
    runner.start("layouts")


def test_the_api_stops_only_with_the_token(tmp_path: Path) -> None:
    """Stopping a measure needs the token like starting one."""
    from tests.test_api_m2 import AUTH, Env

    env = Env(tmp_path, measures=measurer(tmp_path, Launcher()))
    with env.client:
        assert env.client.post("/measures/stop").status_code == 401
        env.client.post("/measures/dev/start", headers=AUTH)
        stopped = env.client.post("/measures/stop", headers=AUTH)
    env.store.close()
    assert stopped.json()["state"] == "stopped"


@pytest.mark.parametrize("name", ["match", "fairness"])
def test_a_check_writes_to_its_own_history(tmp_path: Path, name: str) -> None:
    """The ranking and fairness runs get their own file and no cloud key."""
    launcher = Launcher()
    measurer(tmp_path, launcher).start(name)
    argv, env = launcher.calls[0]
    assert argv[-2:] == ["--history", str(tmp_path / "check-history.jsonl")]
    assert "--split" not in argv
    assert "EVAL_OPENAI_API_KEY" not in env


def test_the_fairness_run_keeps_the_result_files() -> None:
    """A run from the page does not rewrite files of the repository."""
    assert "--no-files" in mr.CHECKS["fairness"].argv


def test_state_lists_the_check_runs(tmp_path: Path) -> None:
    """The history of a check is read apart from the extraction sets."""
    check_history.append(
        "match",
        {"ndcg": 0.9},
        5.0,
        tmp_path / "check-history.jsonl",
        commit="abc",
    )
    state = measurer(tmp_path, Launcher()).state()
    checks = {c["name"]: c["runs"] for c in state["checks"]}
    assert checks["match"][0]["numbers"] == {"ndcg": 0.9}
    assert checks["fairness"] == []
    assert "match" not in [s["name"] for s in state["sets"]]
