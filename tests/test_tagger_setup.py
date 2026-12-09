"""The tagger's install and server as the application drives them.

Stand-ins run the steps and play the server's process: nothing is downloaded
and no model is loaded.
"""

import subprocess
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

import config
from src import private_file
from src.api import tagger_setup
from src.api.app import create_app
from src.api.repository import Repository
from src.identity.store import IdentityStore

TOKEN = "t" * 64
AUTH = {"Authorization": f"Bearer {TOKEN}"}


class Server:
    """A process that runs until it is told to stop."""

    def __init__(self, argv: list[str], env: dict[str, str]) -> None:
        self.argv, self.env, self.ended = argv, env, False

    def poll(self) -> int | None:
        return 0 if self.ended else None

    def terminate(self) -> None:
        self.ended = True

    def wait(self, timeout: float | None = None) -> int:
        return 0


class Machine:
    """Plays the installer and the server."""

    def __init__(self, home: Path, fail_at: str | None = None) -> None:
        self.home, self.fail_at = home, fail_at
        self.steps: list[list[str]] = []
        self.envs: list[dict] = []
        self.servers: list[Server] = []
        self.up = False

    def run(self, argv: list[str], log: Path, env: dict) -> int:
        """Leave behind what the real step leaves."""
        self.steps.append(argv)
        self.envs.append(env)
        if argv[1] == "venv":
            step = "environment"
            made = [tagger_setup.python_of(self.home)]
        elif argv[1] == "pip":
            step, made = "packages", []
        else:
            step = "model"
            local = self.home / "pii-local"
            made = [local / "gliner_config.json", local / "pytorch_model.bin"]
        if step == self.fail_at:
            return 1
        for path in made:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text("x")
        return 0

    def launch(self, argv: list[str], env: dict) -> Server:
        self.servers.append(Server(argv, env))
        return self.servers[-1]

    def probe(self) -> bool:
        return self.up


@pytest.fixture
def machine(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Machine:
    monkeypatch.setattr(tagger_setup.shutil, "which", lambda name: name)
    monkeypatch.setattr(config, "TAGGER_INSTALL_BYTES", 0)
    return Machine(tmp_path / "tagger")


def setup_of(machine: Machine) -> tagger_setup.Tagger:
    return tagger_setup.Tagger(
        machine.home, machine.run, machine.launch, machine.probe
    )


def test_an_install_runs_the_three_steps(machine: Machine) -> None:
    setup = setup_of(machine)
    assert setup.state()["install"] == "missing"
    setup.start_install(wait=True)
    assert setup.state()["install"] == "installed"
    assert len(machine.steps) == 3
    assert "--require-hashes" in machine.steps[1]
    assert Path(machine.steps[2][1]).as_posix().endswith("tagger/fetch.py")
    token = machine.home / "token"
    assert len(token.read_text()) == 64
    assert not private_file.exposed(token)


@pytest.mark.parametrize("step", tagger_setup.STEPS)
def test_a_failed_step_is_named(machine: Machine, step: str) -> None:
    machine.fail_at = step
    setup = setup_of(machine)
    setup.start_install(wait=True)
    state = setup.state()
    assert (state["install"], state["failure"]) == ("failed", step)


def test_a_failed_reinstall_is_not_installed(machine: Machine) -> None:
    """The files of an earlier install must not hide a half done one."""
    setup = setup_of(machine)
    setup.start_install(wait=True)
    machine.fail_at = "packages"
    with pytest.raises(tagger_setup.RefusedError):
        setup.start_install(wait=True)
    with pytest.raises(tagger_setup.RefusedError):
        tagger_setup.install(machine.home, machine.run)
    assert not tagger_setup.installed(machine.home)


def test_a_full_disk_stops_before_any_step(
    machine: Machine, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(config, "TAGGER_INSTALL_BYTES", 1 << 62)
    setup = setup_of(machine)
    setup.start_install(wait=True)
    assert setup.state()["failure"] == "disk"
    assert not machine.steps


def test_another_install_is_seen(machine: Machine) -> None:
    """The demo and the working application share the folder."""
    held = tagger_setup.lock_install(machine.home)
    setup = setup_of(machine)
    assert setup.state()["install"] == "installing"
    with pytest.raises(tagger_setup.RefusedError, match="installing"):
        setup.start_install(wait=True)
    held.close()
    assert setup.state()["install"] == "missing"


def test_children_get_no_secret(
    machine: Machine, monkeypatch: pytest.MonkeyPatch
) -> None:
    secrets_of_the_api = (
        "IDENTITY_DB_KEY",
        "API_TOKEN",
        "EVAL_OPENAI_API_KEY",
    )
    for name in secrets_of_the_api:
        monkeypatch.setenv(name, "secret-value")
    setup = setup_of(machine)
    setup.start_install(wait=True)
    setup.switch(True)
    for env in (*machine.envs, machine.servers[0].env):
        assert "secret-value" not in env.values()
    assert machine.servers[0].env["HF_HUB_OFFLINE"] == "1"


def test_on_and_off_follow_the_server(machine: Machine) -> None:
    setup = setup_of(machine)
    setup.start_install(wait=True)
    assert setup.state()["server"] == "off"
    setup.switch(True)
    assert config.tagger_enabled()
    assert setup.state()["server"] == "starting"
    machine.up = True
    assert setup.state()["server"] == "running"
    setup.switch(False)
    assert not config.tagger_enabled()
    assert machine.servers[0].ended
    assert str(machine.home / "token") in machine.servers[0].argv


def test_a_dead_server_can_be_started_again(machine: Machine) -> None:
    setup = setup_of(machine)
    setup.start_install(wait=True)
    setup.switch(True)
    machine.servers[0].ended = True
    assert setup.state()["server"] == "stopped"
    setup.switch(True)
    assert len(machine.servers) == 2


def test_a_server_that_answers_is_not_doubled(machine: Machine) -> None:
    setup = setup_of(machine)
    setup.start_install(wait=True)
    machine.up = True
    setup.switch(True)
    assert not machine.servers


def test_it_cannot_be_switched_on_uninstalled(machine: Machine) -> None:
    with pytest.raises(tagger_setup.RefusedError, match="missing"):
        setup_of(machine).switch(True)
    assert not config.tagger_enabled()


def test_a_forced_tagger_stays_on(
    machine: Machine, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv(config.TAGGER_VARIABLE, "1")
    setup = setup_of(machine)
    with pytest.raises(tagger_setup.RefusedError, match="fixed"):
        setup.switch(False)
    assert setup.state()["fixed"] and setup.state()["enabled"]


def test_a_broken_choice_counts_as_on() -> None:
    """A protection is not dropped because its file broke."""
    config.TAGGER_SETTINGS_PATH.write_text("{")
    assert config.tagger_enabled()


class Stuck(Server):
    """A server that does not end when asked."""

    killed = False

    def wait(self, timeout: float | None = None) -> int:
        raise subprocess.TimeoutExpired("tagger", timeout)

    def kill(self) -> None:
        self.killed = True


def test_a_stuck_server_is_killed(machine: Machine) -> None:
    setup = setup_of(machine)
    setup.process = stuck = Stuck([], {})
    setup.stop()
    assert stuck.killed and setup.process is None


def app_with(tmp_path: Path, **services: object) -> TestClient:
    store = IdentityStore(tmp_path / "id.db", "tagger-setup-key-" + "k" * 24)
    app = create_app(
        store,
        repository=Repository(),
        token=TOKEN,
        allowed_hosts=("testserver",),
        **services,
    )
    return TestClient(app)


def test_the_routes_need_the_token(tmp_path: Path, machine: Machine) -> None:
    client = app_with(tmp_path, tagger=setup_of(machine))
    assert client.get("/tagger").status_code == 401
    assert client.post("/tagger/install").status_code == 401
    assert client.put("/tagger", json={"enabled": True}).status_code == 401
    assert not machine.steps and not config.tagger_enabled()


def test_the_routes_say_why_not(tmp_path: Path, machine: Machine) -> None:
    client = app_with(tmp_path, tagger=setup_of(machine))
    assert client.get("/tagger", headers=AUTH).json()["install"] == "missing"
    refused = client.put("/tagger", headers=AUTH, json={"enabled": True})
    assert (refused.status_code, refused.json()["detail"]) == (409, "missing")


def test_a_test_app_installs_nothing(tmp_path: Path) -> None:
    client = app_with(tmp_path)
    assert client.get("/tagger", headers=AUTH).status_code == 404
    assert client.post("/tagger/install", headers=AUTH).status_code == 404
