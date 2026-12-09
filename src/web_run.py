"""Start the interface's development server in its container.

`task web` and `task web-demo` call this. It does what a shell script did
there, so that it also runs where there is no such shell: the sign-in page
for the browser is started first (when asked), the API token is taken from
`.env` or from the file the API made, and the container is started with
what it needs and no more.

It does not install Docker, and it does not stop the container: the
container ends with Ctrl+C in the terminal that runs it.
"""

import argparse
import os
import subprocess
import sys
from collections.abc import Mapping
from pathlib import Path

import config
from src import open_app

ROOT = Path(__file__).resolve().parent.parent
DEMO_API_URL = "http://127.0.0.1:8001"
# The packages are installed on the first run, without the secrets the
# interface is given: an install script of a package may read its
# environment.
SCRIPT = (
    "[ -d node_modules ] || env -u DEV_API_TOKEN -u DEV_SIGNIN_CODE "
    "npm install; npm run dev"
)


def token_of(environ: Mapping[str, str], token_file: Path) -> str:
    """Return the API token: from the settings, else from the file."""
    kept = environ.get(config.API_TOKEN_VARIABLE, "")
    if kept:
        return kept
    try:
        return token_file.read_text(encoding="utf-8").strip()
    except OSError:
        return ""


def user_ids() -> tuple[str, str]:
    """Return the user and group the container writes files as.

    Docker Desktop on Windows has no such numbers and does not use them.
    """
    if hasattr(os, "getuid"):
        return str(os.getuid()), str(os.getgid())
    return "1000", "1000"


def command(environ: Mapping[str, str], demo: bool) -> list[str]:
    """Return the command that runs the container."""
    words = ["docker", "compose", "--profile", "web", "run", "--rm"]
    # `run` leaves the ports of the service unpublished unless told to; on
    # Windows the interface is reached through the published port.
    words += ["--service-ports", "--no-deps", "-e", "DEV_API_TOKEN"]
    if environ.get("DEV_SIGNIN_CODE"):
        words += ["-e", "DEV_SIGNIN_CODE"]
    if demo:
        words += ["-e", f"VITE_API_URL={DEMO_API_URL}"]
    return words + ["web", "sh", "-c", SCRIPT]


def browser_environment(environ: Mapping[str, str]) -> dict[str, str]:
    """Return the environment of the program that opens the browser.

    A browser inherits it, so no secret of the application goes in.
    """
    secret = {
        config.IDENTITY_KEY_VARIABLE,
        config.API_TOKEN_VARIABLE,
        *config.EVAL_KEY_VARIABLES,
    }
    return {k: v for k, v in environ.items() if k not in secret}


def main(argv: list[str] | None = None) -> int:
    """Run the container; open the browser too when asked."""
    cli = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    cli.add_argument("--open", action="store_true")
    cli.add_argument("--demo", action="store_true")
    args = cli.parse_args(argv)
    environ = dict(os.environ)
    opener = None
    if args.open:
        environ["DEV_SIGNIN_CODE"] = open_app.new_code()
        opener = subprocess.Popen(
            [sys.executable, "-m", "src.open_app"],
            cwd=ROOT,
            env=browser_environment(environ),
        )
    folder = ROOT / "data" / ("demo" if args.demo else "")
    environ["DEV_API_TOKEN"] = token_of(environ, folder / "api-token")
    environ["WEB_UID"], environ["WEB_GID"] = user_ids()
    try:
        return subprocess.run(
            command(environ, args.demo), cwd=ROOT, env=environ, check=False
        ).returncode
    finally:
        if opener is not None and opener.poll() is None:
            opener.terminate()


if __name__ == "__main__":
    raise SystemExit(main())
