"""Start the API inside its container (`docker compose --profile app up`).

On the machine `task start` makes the settings file and the identity key and
then starts the API. With only Docker installed there is no `task`, so the
container does the same before it starts: `.env` from `.env.example` when
there is none and the identity key when it is missing. The key is written into
the clone's own `.env` (mounted at /app) and is never replaced or printed. The
API token needs no step: the API makes one of its own in `data/api-token` when
the environment sets none.

It loads `.env` into the environment of the API, as `task` does with its
`dotenv` setting: a variable that Compose already set wins over the file.

On the host network (`CITEHIRE_NETWORK=host`, WSL with mirrored networking)
it listens on the loopback only.

What it does not do: start the interface or the models (other services of the
same Compose project), or open a browser (a container cannot; the interface
prints the sign-in link).
"""

import os
import sys
from collections.abc import MutableMapping
from pathlib import Path

import config
from src import env_file
from src.identity import make_key

ROOT = Path(__file__).resolve().parent.parent
PORT = "8000"


def parse(text: str) -> dict[str, str]:
    """Return the variables of an env file, without empty ones.

    A line is `NAME=value`; blank lines and `#` lines are skipped, and one
    pair of quotes around a value is taken off.
    """
    found: dict[str, str] = {}
    for line in text.splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        name, _, value = line.partition("=")
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
            value = value[1:-1]
        if value:
            found[name.strip()] = value
    return found


def load(path: Path, environ: MutableMapping[str, str]) -> None:
    """Put the variables of an env file into the environment.

    A variable that is already set is kept, so Compose can override the file.
    """
    for name, value in parse(path.read_text(encoding="utf-8")).items():
        environ.setdefault(name, value)


def prepare(root: Path = ROOT) -> None:
    """Make `.env` and the identity key when they are missing."""
    if env_file.make(root):
        print(".env made from .env.example")
    path = root / ".env"
    outcome = make_key.ensure_key(path)
    print(make_key.describe(outcome, path))
    if outcome.too_short:
        raise SystemExit(1)


def bind_address(environ: MutableMapping[str, str]) -> str:
    """Return the address the API listens on in its container.

    On a network of its own it listens on every address, for Docker to pass
    the port on (the port is published on the machine's loopback only). On
    the host network it would then listen on every interface of the
    machine, which WSL's mirrored networking puts on the LAN, so there it is
    the loopback whatever else is set.
    """
    if environ.get(config.NETWORK_VARIABLE, "").strip() == "host":
        return "127.0.0.1"
    return "0.0.0.0"


def main() -> int:
    """Prepare the settings, then replace this process with the API."""
    prepare()
    load(ROOT / ".env", os.environ)
    os.execvp(
        "uvicorn",
        [
            "uvicorn",
            "src.api.app:create_default_app",
            "--factory",
            "--host",
            bind_address(os.environ),
            "--port",
            PORT,
        ],
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
