"""Make the passphrase of the identity store, safely, in one command.

`task identity-key` puts a random `IDENTITY_DB_KEY` into `.env` when there
is none. The passphrase cannot be recovered (a lost one makes the store
unreadable), so the rule is simple: an existing key is never replaced,
never shortened and never printed. What this does:

- a key that is set is left alone (the file is not even rewritten); a
  short one is reported and also left alone, because replacing it would
  lock the identities already stored;
- a missing line is added at the end; an empty line (also `=""`) is filled
  in place; of repeated lines the last counts, as in dotenv;
- a missing file is created, readable by the owner only; an existing file
  keeps its permissions and every other line as it was;
- the value is 64 hex characters from `secrets.token_hex(32)`; it goes
  to the file and nowhere else: only its length is reported.

`task jitsi-keys` does the same for the three secrets of the Jitsi server
(`.env.jitsi`, see config.JITSI_SECRET_VARIABLES): each one that is set is
kept, each one that is missing is made; only lengths are printed.

It does not move or back up a key, and it cannot tell a key you meant to
keep from one you pasted by mistake. Keep a copy of `.env` somewhere safe.
"""

import argparse
import os
import re
import secrets
import stat
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path

import config
from src import private_file, system

ROOT = Path(__file__).resolve().parent.parent.parent


# The variable name, with an optional `export ` and spaces around "=".
def line_pattern(name: str) -> re.Pattern[str]:
    """Match a line of the env file that sets a variable."""
    return re.compile(rf"^\s*(?:export\s+)?{re.escape(name)}\s*=(.*)$")


KEY_BYTES = 32


@dataclass(frozen=True)
class Outcome:
    """What was done, and how long the key is (never its value)."""

    # "kept", "added", "filled" or "created".
    action: str
    length: int
    # True when an existing key is shorter than the store accepts.
    too_short: bool = False
    # True when the file was readable by group or others and was closed.
    tightened: bool = False
    # True when a key that was kept sits in a file others can read.
    exposed: bool = False


def value_of(raw: str) -> str:
    """Read the value of a line: without spaces, quotes or a comment."""
    text = raw.strip()
    if text[:1] in ("'", '"'):
        end = text.find(text[0], 1)
        return text[1:end] if end > 0 else text[1:]
    return text.split(" #", 1)[0].strip()


def effective_line(
    lines: list[str], name: str = config.IDENTITY_KEY_VARIABLE
) -> tuple[int, str] | None:
    """Return the index and value of the line that counts, or None."""
    found = None
    pattern = line_pattern(name)
    for index, line in enumerate(lines):
        match = pattern.match(line)
        if match:
            found = (index, value_of(match.group(1)))
    return found


def write_file(path: Path, text: str, mode: int) -> None:
    """Write a file in one step, so a crash never leaves half a key."""
    handle, temporary = tempfile.mkstemp(dir=path.parent, prefix=".env.")
    try:
        with os.fdopen(handle, "w", encoding="utf-8") as stream:
            # Closed to others while it is still empty.
            private_file.restrict(Path(temporary))
            stream.write(text)
        os.chmod(temporary, mode)
        # Windows does not replace a file that is marked read-only.
        if system.WINDOWS and path.exists():
            os.chmod(path, stat.S_IWRITE)
        os.replace(temporary, path)
    except BaseException:
        os.unlink(temporary)
        raise


def ensure_key(
    path: Path,
    name: str = config.IDENTITY_KEY_VARIABLE,
    minimum: int = config.IDENTITY_KEY_MIN_LENGTH,
) -> Outcome:
    """Make sure the env file sets a secret variable, making one if not.

    Args:
        path: The env file (`.env`); created when it does not exist.
        name: The variable: the identity key, or another secret such as
            the API token (`task api-token`).
        minimum: The length below which an existing value is reported.
    """
    if not path.exists():
        key = secrets.token_hex(KEY_BYTES)
        write_file(path, f"{name}={key}\n", 0o600)
        return Outcome("created", len(key))
    text = path.read_text(encoding="utf-8")
    lines = text.splitlines()
    found = effective_line(lines, name)
    if found and found[1]:
        length = len(found[1])
        return Outcome(
            "kept",
            length,
            length < minimum,
            exposed=private_file.exposed(path),
        )
    key = secrets.token_hex(KEY_BYTES)
    entry = f"{name}={key}"
    if found:
        lines[found[0]] = entry
        action = "filled"
    else:
        lines.append(entry)
        action = "added"
    mode = path.stat().st_mode & 0o700
    tightened = private_file.exposed(path)
    write_file(path, "\n".join(lines) + "\n", mode)
    return Outcome(action, len(key), tightened=tightened)


def closing_command(name: str) -> str:
    """Write the command that closes a file to others on this system."""
    if system.WINDOWS:
        return f'icacls {name} /inheritance:r /grant:r "${{env:USERNAME}}:F"'
    return f"chmod 600 {name}"


def describe(
    outcome: Outcome,
    path: Path,
    name: str = config.IDENTITY_KEY_VARIABLE,
    minimum: int = config.IDENTITY_KEY_MIN_LENGTH,
) -> str:
    """Say what happened in one line, without the key."""
    if outcome.action == "kept":
        text = f"{name} is already set (length {outcome.length}); not changed"
        if outcome.too_short:
            text += (
                f"; it is shorter than the {minimum} characters needed, and "
                "it is never replaced here: decide by hand"
            )
        if outcome.exposed:
            text += (
                f"; warning: {path.name} can be read by others, "
                f"run {closing_command(path.name)}"
            )
        return text
    verb = {"created": "created", "added": "added", "filled": "filled in"}
    text = f"{name} {verb[outcome.action]} in {path.name} "
    text += f"(length {outcome.length})"
    if name == config.IDENTITY_KEY_VARIABLE:
        text += "; keep a copy of the file, a lost key cannot be recovered"
    if outcome.tightened:
        text += (
            f"; {path.name} could be read by others and is now readable by "
            "you only"
        )
    return text


def make_jitsi_secrets(path: Path) -> int:
    """Make the three secrets of the Jitsi server in its own env file.

    The same rules as for the identity key: one that is set is never
    replaced or printed (only its length is), a missing file is created for
    the owner only. Exit 1 when one that is set is shorter than needed.
    """
    short = False
    for name in config.JITSI_SECRET_VARIABLES:
        outcome = ensure_key(path, name, config.JITSI_SECRET_MIN_LENGTH)
        print(describe(outcome, path, name, config.JITSI_SECRET_MIN_LENGTH))
        short = short or outcome.too_short
    return 1 if short else 0


def main(argv: list[str] | None = None) -> int:
    """Make the key in `.env` (or the file given) and report the length."""
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--env", type=Path, default=ROOT / ".env")
    parser.add_argument(
        "--name",
        choices=[config.IDENTITY_KEY_VARIABLE, config.API_TOKEN_VARIABLE],
        default=config.IDENTITY_KEY_VARIABLE,
    )
    parser.add_argument("--env-jitsi", type=Path, default=None)
    parser.add_argument(
        "--jitsi",
        action="store_true",
        help="make the secrets of the Jitsi server in .env.jitsi",
    )
    args = parser.parse_args(argv)
    if args.jitsi:
        return make_jitsi_secrets(
            args.env_jitsi or ROOT / config.JITSI_ENV_FILE
        )
    minimum = (
        config.API_TOKEN_MIN_LENGTH
        if args.name == config.API_TOKEN_VARIABLE
        else config.IDENTITY_KEY_MIN_LENGTH
    )
    outcome = ensure_key(args.env, args.name, minimum)
    print(describe(outcome, args.env, args.name, minimum))
    return 1 if outcome.too_short else 0


if __name__ == "__main__":
    sys.exit(main())
