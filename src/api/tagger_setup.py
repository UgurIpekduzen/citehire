"""Install the optional name tagger and run its server for the application.

The tagger was installed, started and switched on with commands; a person
now does all three on the System page (every action happens inside the
application). The steps are the same either way: `task tagger-install` runs
this module, so there is one list of them. The packages are installed with
their hashes and the model files are checked by `tagger/fetch.py`.

The install and the server are processes of their own and are given only
the variables of `PASSED`: neither the identity key nor the API token of
the application reaches them. The server's output is thrown away, so
nothing of a CV can end up in a file.

Switching on keeps a choice in `config.TAGGER_SETTINGS_PATH` and starts the
server; while it does not answer a CV is refused (`src/identity/tagger.py`),
here too. What it does not do: remove an install, restart a server that
died (a person starts it again on the page), or stop a server that another
program started.
"""

import json
import os
import secrets
import shutil
import subprocess
import sys
import threading
import urllib.error
import urllib.request
from collections.abc import Callable
from pathlib import Path

import config
from src import private_file, system

ROOT = Path(config.__file__).parent

# The steps of an install in order; the page names the one that runs.
STEPS = ("environment", "packages", "model")

# The variables a child process is given. An allow list, because the
# environment of the API holds secrets and an installer needs none of them.
PASSED = (
    "PATH",
    "HOME",
    "LANG",
    "LC_ALL",
    "TMPDIR",
    "XDG_CACHE_HOME",
    "UV_CACHE_DIR",
    "LD_LIBRARY_PATH",
    # Windows: without these Python and uv do not find the system, the
    # profile or a place for temporary files.
    "SYSTEMROOT",
    "SYSTEMDRIVE",
    "WINDIR",
    "COMSPEC",
    "PATHEXT",
    "TEMP",
    "TMP",
    "USERPROFILE",
    "APPDATA",
    "LOCALAPPDATA",
    "CUDA_VISIBLE_DEVICES",
    "HTTP_PROXY",
    "HTTPS_PROXY",
    "NO_PROXY",
    "http_proxy",
    "https_proxy",
    "no_proxy",
    "SSL_CERT_FILE",
)

# Runs one step to its end and returns its exit code.
Run = Callable[[list[str], Path, dict[str, str]], int]
Launch = Callable[[list[str], dict[str, str]], subprocess.Popen]
Probe = Callable[[], bool]


class RefusedError(Exception):
    """A step the current state does not allow; `code` says why."""

    def __init__(self, code: str) -> None:
        """Keep the code."""
        super().__init__(code)
        self.code = code


def child_env(source: dict[str, str], extra: dict[str, str]) -> dict:
    """Return the variables of a child process."""
    env = {k: v for k, v in source.items() if k in PASSED}
    env.update(extra)
    return env


def python_of(home: Path) -> Path:
    """Return the interpreter of the tagger's own environment."""
    return system.venv_python(home / ".venv")


def installed(home: Path) -> bool:
    """Tell whether every part of an install is there.

    The local model config is written by `fetch.py` after every file passed
    its hash, and an install removes it before it starts, so a half done
    install is not taken for a whole one.
    """
    return all(
        path.exists()
        for path in (
            python_of(home),
            home / "pii-local" / "gliner_config.json",
            home / "pii-local" / "pytorch_model.bin",
            home / "token",
        )
    )


def commands(home: Path) -> dict[str, list[str]]:
    """Return the command of each step."""
    python = str(python_of(home))
    return {
        "environment": [
            "uv",
            "venv",
            "-q",
            "--clear",
            "--python",
            "3.12",
            str(home / ".venv"),
        ],
        "packages": [
            "uv",
            "pip",
            "install",
            "-q",
            "--python",
            python,
            "--require-hashes",
            "--index-url",
            config.TAGGER_WHEEL_INDEX,
            "--extra-index-url",
            "https://pypi.org/simple",
            "--index-strategy",
            "unsafe-best-match",
            "-r",
            str(ROOT / "tagger" / "requirements.txt"),
        ],
        "model": [python, str(ROOT / "tagger" / "fetch.py"), str(home)],
    }


def run_step(argv: list[str], log: Path, env: dict[str, str]) -> int:
    """Run one step with its output added to the log of the install."""
    with log.open("ab") as out:
        return subprocess.run(
            argv,
            cwd=ROOT,
            env=env,
            stdout=out,
            stderr=subprocess.STDOUT,
            stdin=subprocess.DEVNULL,
            check=False,
        ).returncode


def write_token(home: Path) -> None:
    """Make the server's token, readable by its owner, if there is none."""
    path = home / "token"
    if not path.exists():
        private_file.prepare(path)
        path.write_text(secrets.token_hex(32), encoding="utf-8")


def lock_install(home: Path):
    """Take the lock of the install; None when another process holds it.

    The demo and the working application share one install.
    """
    home.mkdir(parents=True, exist_ok=True)
    handle = (home / "install.lock").open("a")
    if not system.lock(handle.fileno(), wait=False):
        handle.close()
        return None
    return handle


def install(
    home: Path,
    run: Run = run_step,
    note: Callable[[str], None] = lambda step: None,
) -> None:
    """Install the tagger, step by step.

    Raises:
        RefusedError: `uv` (not found), `disk` (too little room) or the name
            of the step that failed.
    """
    if shutil.which("uv") is None:
        raise RefusedError("uv")
    home.mkdir(parents=True, exist_ok=True)
    if not python_of(home).exists():
        if shutil.disk_usage(home).free < config.TAGGER_INSTALL_BYTES:
            raise RefusedError("disk")
    (home / "pii-local" / "gliner_config.json").unlink(missing_ok=True)
    log = home / "install.log"
    log.write_bytes(b"")
    env = child_env(dict(os.environ), {"PYTHONUNBUFFERED": "1"})
    for step, argv in commands(home).items():
        note(step)
        if run(argv, log, env) != 0:
            raise RefusedError(step)
    write_token(home)


def start_server(argv: list[str], env: dict[str, str]) -> subprocess.Popen:
    """Start the server; its output is not kept."""
    return subprocess.Popen(
        argv,
        cwd=ROOT,
        env=env,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        stdin=subprocess.DEVNULL,
    )


def answers() -> bool:
    """Tell whether a tagger answers with the token of this install."""
    try:
        token = config.TAGGER_TOKEN_PATH.read_text(encoding="utf-8").strip()
        request = urllib.request.Request(
            config.TAGGER_URL,
            data=json.dumps({"text": "ready"}).encode(),
            headers={
                "content-type": "application/json",
                "x-tagger-token": token,
            },
            method="POST",
        )
        with urllib.request.urlopen(
            request, timeout=config.TAGGER_PROBE_SECONDS
        ):
            return True
    except (urllib.error.URLError, TimeoutError, OSError):
        return False


def keep_choice(path: Path, enabled: bool) -> None:
    """Write the choice whole, so a reader never sees half of it."""
    path.parent.mkdir(parents=True, exist_ok=True)
    draft = path.with_suffix(".new")
    draft.write_text(json.dumps({"enabled": enabled}), encoding="utf-8")
    draft.replace(path)


class Tagger:
    """The install and the server, as the System page drives them."""

    def __init__(
        self,
        home: Path | None = None,
        run: Run = run_step,
        launch: Launch = start_server,
        probe: Probe = answers,
    ) -> None:
        """Keep where the install is; tests give stand-in processes."""
        self.home = home or config.TAGGER_HOME
        self.run = run
        self.launch = launch
        self.probe = probe
        self.guard = threading.Lock()
        # Looking whether the install lock is free takes it for a moment,
        # so two looks at once would take each other for an install.
        self.looking = threading.Lock()
        self.process: subprocess.Popen | None = None
        self.step: str | None = None
        self.failure: str | None = None

    def install_state(self) -> str:
        """Return `installing`, `installed`, `failed` or `missing`."""
        if self.step is not None:
            return "installing"
        if self.home.exists():
            with self.looking:
                held = lock_install(self.home)
                if held is None:
                    return "installing"
                held.close()
        if installed(self.home):
            return "installed"
        return "failed" if self.failure else "missing"

    def server_state(self) -> str:
        """Return `off`, `running`, `starting` or `stopped`."""
        if not config.tagger_enabled():
            return "off"
        if self.probe():
            return "running"
        if self.process is not None and self.process.poll() is None:
            return "starting"
        return "stopped"

    def state(self) -> dict:
        """Return what the page shows."""
        install_state = self.install_state()
        return {
            "install": install_state,
            "step": self.step,
            "steps": list(STEPS),
            "failure": self.failure if install_state == "failed" else None,
            "enabled": config.tagger_enabled(),
            "fixed": config.tagger_forced(),
            "server": self.server_state(),
        }

    def start_install(self, wait: bool = False) -> None:
        """Install in a thread of its own.

        Args:
            wait: Install in this thread (tests).

        Raises:
            RefusedError: `installed` or `installing`.
        """
        with self.guard:
            now = self.install_state()
            if now in ("installed", "installing"):
                raise RefusedError(now)
            with self.looking:
                held = lock_install(self.home)
            if held is None:
                raise RefusedError("installing")
            self.step, self.failure = STEPS[0], None
        if wait:
            self.finish_install(held)
        else:
            threading.Thread(
                target=self.finish_install, args=(held,), daemon=True
            ).start()

    def note_step(self, step: str) -> None:
        """Keep which step runs."""
        self.step = step

    def finish_install(self, held) -> None:
        """Run the steps and keep how they ended."""
        try:
            install(self.home, self.run, self.note_step)
        except RefusedError as refused:
            self.failure = refused.code
        except OSError:
            self.failure = self.step
        finally:
            self.step = None
            held.close()

    def switch(self, enabled: bool) -> None:
        """Turn the tagger on or off.

        Turning on starts the server unless one answers already, so it also
        starts again a server that died.

        Raises:
            RefusedError: `missing` when it is not installed, `fixed` when
                the installation keeps it on.
        """
        if not enabled and config.tagger_forced():
            raise RefusedError("fixed")
        if enabled and not installed(self.home):
            raise RefusedError("missing")
        keep_choice(config.TAGGER_SETTINGS_PATH, enabled)
        if enabled:
            self.resume()
        else:
            self.stop()

    def resume(self) -> None:
        """Start the server when the tagger is on and nothing answers."""
        if not config.tagger_enabled() or not installed(self.home):
            return
        with self.guard:
            if self.process is not None and self.process.poll() is None:
                return
            if self.probe():
                return
            argv = [
                str(python_of(self.home)),
                str(ROOT / "tagger" / "serve.py"),
                "--model",
                str(self.home / "pii-local"),
                "--token-file",
                str(self.home / "token"),
            ]
            env = child_env(
                dict(os.environ),
                {"HF_HUB_OFFLINE": "1", "TRANSFORMERS_OFFLINE": "1"},
            )
            self.process = self.launch(argv, env)

    def stop(self) -> None:
        """End the server this object started, if it did."""
        with self.guard:
            if self.process is None:
                return
            self.process.terminate()
            try:
                self.process.wait(timeout=10)
            except subprocess.TimeoutExpired:
                self.process.kill()
            self.process = None


def main() -> int:
    """Install from a terminal (`task tagger-install`)."""
    held = lock_install(config.TAGGER_HOME)
    if held is None:
        print("an install is running already", file=sys.stderr)
        return 1
    try:
        install(config.TAGGER_HOME, note=print)
    except RefusedError as refused:
        print(
            f"install failed at: {refused.code} (see "
            f"{config.TAGGER_HOME / 'install.log'})",
            file=sys.stderr,
        )
        return 1
    finally:
        held.close()
    print("tagger installed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
