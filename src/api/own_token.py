"""Give the API a token of its own when none is set.

The approval endpoints need a bearer token (`config.API_TOKEN_VARIABLE`).
A person who starts the application should not have to make one in a
terminal first (decided 2026-12-04: the interface never sends a person to
a command), so the real API reads a token from a file in its data folder
and writes one there, owner-only, when the file is missing or holds no
usable token. A token set in the environment still wins.

What it does not do: print or log the token, hand it to a page (`task
web` passes the file's token to the dev server, which serves it only to
a page opened by its sign-in link, `web/dev-key.ts`), or replace a good
token that is already in the file.
"""

import secrets
from pathlib import Path

import config
from src import private_file


def read(path: Path) -> str | None:
    """Return the token kept in a file, or None if it holds none usable."""
    try:
        token = path.read_text(encoding="ascii").strip()
    except (OSError, UnicodeDecodeError):
        return None
    if len(token) < config.API_TOKEN_MIN_LENGTH or not token.isalnum():
        return None
    return token


def read_or_make(path: Path) -> str:
    """Return the token in a file, writing a new one there first if needed.

    The file is made owner-only before the token is written into it, so it
    is never readable by others, even for a moment.
    """
    kept = read(path)
    if kept is not None:
        private_file.prepare(path)
        return kept
    path.parent.mkdir(parents=True, exist_ok=True)
    private_file.prepare(path)
    token = secrets.token_hex(32)
    path.write_text(token + "\n", encoding="ascii")
    return token


def main() -> int:
    """Make the API's own token before the API starts (`task start`).

    The dev server of the interface is handed the token when it starts; on
    a first start it would come up before the API had written the file, so
    `task start` makes it first. Says only where the token is and its
    length, never the token.
    """
    if config.api_token() is not None:
        print("API token: set in the environment")
        return 0
    token = read_or_make(config.API_TOKEN_FILE)
    print(f"API token: {config.API_TOKEN_FILE.name} ({len(token)} characters)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
