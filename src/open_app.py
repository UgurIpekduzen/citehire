"""Open the interface in the person's browser, signed in.

`task start` makes a code for the run, gives it to the interface's server
(`web/dev-key.ts`) and starts this module beside it. When the API and the
interface answer, the browser is asked to open a small page that sends it to
the sign-in link, so the person types no key and copies no link.

The code is never put on a command line, where other users of the machine
could read it: the browser is given the name of a file only its owner can
read, and the file is removed shortly after.

What it does not do: see whether a window came up (the link is printed by
the interface for that case), choose a browser (the machine's own opens it),
or open anything for `task web` alone.
"""

import json
import os
import secrets
import shutil
import subprocess
import sys
import time
import urllib.error
import urllib.request
from collections.abc import Callable
from pathlib import Path

import config
from src import private_file, system

CODE_VARIABLE = "DEV_SIGNIN_CODE"
# Where Windows keeps it, for a WSL that adds no Windows folder to PATH.
EXPLORER = Path("/mnt/c/Windows/explorer.exe")


def new_code() -> str:
    """Return a code for one run of the interface."""
    return secrets.token_urlsafe(24)


def page(code: str) -> str:
    """Return the page that sends a browser to the sign-in link.

    `replace` keeps the file out of the browser's history.
    """
    link = json.dumps(f"{config.OPEN_APP_URL}/#signin={code}")
    return (
        '<!doctype html>\n<meta charset="utf-8">\n<title>CiteHire</title>\n'
        f"<script>location.replace({link})</script>\n"
    )


def in_wsl() -> bool:
    """Tell whether this is a Linux inside Windows."""
    return "WSL_DISTRO_NAME" in os.environ


def windows_path(path: Path) -> str:
    """Return the name Windows knows a file of this Linux by."""
    found = subprocess.run(
        ["wslpath", "-w", str(path)],
        capture_output=True,
        text=True,
        check=True,
    )
    return found.stdout.strip()


def opener(path: Path) -> list[str] | None:
    """Return the command that opens a file in the browser, or None."""
    if system.WINDOWS:
        explorer = shutil.which("explorer.exe")
        return [explorer, str(path)] if explorer else None
    if in_wsl():
        explorer = shutil.which("explorer.exe")
        if explorer is None and EXPLORER.exists():
            explorer = str(EXPLORER)
        return [explorer, windows_path(path)] if explorer else None
    for name in ("xdg-open", "open"):
        found = shutil.which(name)
        if found:
            return [found, str(path)]
    return None


def answers(url: str) -> bool:
    """Tell whether a server answers at an address."""
    try:
        with urllib.request.urlopen(url, timeout=2):
            return True
    except urllib.error.HTTPError:
        return True
    except (urllib.error.URLError, TimeoutError, OSError):
        return False


def wait(
    urls: tuple[str, ...],
    seconds: float,
    ready: Callable[[str], bool] = answers,
    sleep: Callable[[float], None] = time.sleep,
) -> bool:
    """Wait until every address answers; False when the time runs out."""
    waited = 0.0
    while not all(ready(url) for url in urls):
        if waited >= seconds:
            return False
        sleep(1.0)
        waited += 1.0
    return True


def run(command: list[str]) -> None:
    """Ask the system to open it, without handing on the code."""
    env = {k: v for k, v in os.environ.items() if k != CODE_VARIABLE}
    # The exit code says nothing: Windows' explorer returns 1 when it opened.
    subprocess.run(
        command,
        env=env,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        check=False,
    )


def open_signed_in(
    code: str,
    path: Path,
    start: Callable[[list[str]], None] = run,
    find: Callable[[Path], list[str] | None] = opener,
    sleep: Callable[[float], None] = time.sleep,
) -> bool:
    """Open the browser at the sign-in link; False when nothing can."""
    path.parent.mkdir(parents=True, exist_ok=True)
    private_file.prepare(path)
    try:
        path.write_text(page(code), encoding="utf-8")
        command = find(path)
        if command is None:
            return False
        start(command)
        sleep(config.OPEN_APP_KEEP_SECONDS)
        return True
    finally:
        path.unlink(missing_ok=True)


def main(argv: list[str] | None = None) -> int:
    """Print a new code, or wait for the application and open it."""
    arguments = sys.argv[1:] if argv is None else argv
    if arguments == ["--new-code"]:
        print(new_code())
        return 0
    code = os.environ.get(CODE_VARIABLE, "")
    urls = (config.OPEN_APP_API_URL, config.OPEN_APP_URL)
    if not code or not wait(urls, config.OPEN_APP_WAIT_SECONDS):
        return 1
    try:
        opened = open_signed_in(code, config.OPEN_APP_FILE)
    except (OSError, subprocess.SubprocessError):
        opened = False
    if not opened:
        print("No browser could be opened: use the sign-in link above.")
        return 1
    print(
        "The application was opened in your browser. If no window came up, "
        "use the sign-in link above."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
