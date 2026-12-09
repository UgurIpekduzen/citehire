"""Tests for opening the interface signed in."""

from functools import partial
from pathlib import Path

import pytest

import config
from src import open_app, private_file, system

CODE = "c" * 32


class Opened:
    """Stand in for the system: keep what it was asked and could read."""

    def __init__(self, path: Path) -> None:
        """Remember which file to look at while it is there."""
        self.path = path
        self.command: list[str] = []
        self.page = ""
        self.exposed = True

    def __call__(self, command: list[str]) -> None:
        """Read the page as the browser would."""
        self.command = command
        self.page = self.path.read_text(encoding="utf-8")
        self.exposed = private_file.exposed(self.path)


def find(path: Path) -> list[str]:
    """Give a command that only names the file."""
    return ["browser", str(path)]


def test_the_code_is_not_on_the_command_line(tmp_path: Path) -> None:
    """Other users can read command lines, so only a file name is there."""
    path = tmp_path / "open.html"
    seen = Opened(path)
    assert open_app.open_signed_in(CODE, path, seen, find, lambda _: None)
    assert CODE not in " ".join(seen.command)
    assert f"{config.OPEN_APP_URL}/#signin={CODE}" in seen.page


def test_the_page_is_for_its_owner_and_goes(tmp_path: Path) -> None:
    """Nobody else can read it, and it is removed afterwards."""
    path = tmp_path / "open.html"
    seen = Opened(path)
    open_app.open_signed_in(CODE, path, seen, find, lambda _: None)
    assert not seen.exposed
    assert not path.exists()


def test_no_browser_leaves_no_page(tmp_path: Path) -> None:
    """With nothing to open it, the code is not left on the disk."""
    path = tmp_path / "open.html"
    assert not open_app.open_signed_in(CODE, path, find=lambda _: None)
    assert not path.exists()


def test_each_run_has_its_own_code() -> None:
    """The code is long and not the same twice."""
    first, second = open_app.new_code(), open_app.new_code()
    assert first != second
    assert len(first) >= 32


def test_in_wsl_windows_opens_the_file(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The Windows browser is asked, with the name Windows knows."""
    monkeypatch.setattr(system, "WINDOWS", False)
    monkeypatch.setenv("WSL_DISTRO_NAME", "Ubuntu")
    monkeypatch.setattr(open_app.shutil, "which", lambda name: f"/w/{name}")
    monkeypatch.setattr(
        open_app, "windows_path", lambda path: "W:" + path.name
    )
    command = open_app.opener(Path("/x/open.html"))
    assert command == ["/w/explorer.exe", "W:open.html"]


def test_on_windows_the_explorer_opens_it(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """With no Linux around, Windows' own explorer is asked."""
    monkeypatch.setattr(system, "WINDOWS", True)
    monkeypatch.setattr(open_app.shutil, "which", lambda name: f"C:/w/{name}")
    command = open_app.opener(Path("/x/open.html"))
    assert command == ["C:/w/explorer.exe", str(Path("/x/open.html"))]
    monkeypatch.setattr(open_app.shutil, "which", lambda name: None)
    assert open_app.opener(Path("/x/open.html")) is None


def test_on_linux_the_desktop_opens_it(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Without Windows around, the desktop's own opener is used."""
    monkeypatch.setattr(system, "WINDOWS", False)
    monkeypatch.delenv("WSL_DISTRO_NAME", raising=False)
    monkeypatch.setattr(open_app.shutil, "which", lambda name: f"/u/{name}")
    command = open_app.opener(Path("/x/open.html"))
    assert command == ["/u/xdg-open", str(Path("/x/open.html"))]
    monkeypatch.setattr(open_app.shutil, "which", lambda name: None)
    assert open_app.opener(Path("/x/open.html")) is None


def later(asked: list[str], url: str) -> bool:
    """Answer only from the fourth question on."""
    asked.append(url)
    return len(asked) > 3


def test_the_wait_ends_when_both_answer() -> None:
    """Both servers must be up, so the first screen shows no error."""
    ready = partial(later, [])
    assert open_app.wait(("a", "b"), 10, ready, lambda _: None)


def test_the_wait_gives_up() -> None:
    """A server that never comes does not keep the helper running."""
    slept: list[float] = []
    assert not open_app.wait(("a",), 3, lambda _: False, slept.append)
    assert len(slept) == 3


def test_the_browser_is_not_given_the_code(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The variable that carries the code stays out of the child."""
    given: dict = {}
    monkeypatch.setenv(open_app.CODE_VARIABLE, CODE)
    monkeypatch.setattr(
        open_app.subprocess,
        "run",
        lambda command, **kwargs: given.update(kwargs),
    )
    open_app.run(["browser"])
    assert open_app.CODE_VARIABLE not in given["env"]
