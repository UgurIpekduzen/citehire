"""Make the file of settings on the first start.

`task start` calls this before anything reads `.env`: when there is none,
it is a copy of `.env.example`. The file is closed to other users of the
machine before the first line goes in, because the identity key and the API
token are written into it next.

It does not change a file that is there, and it does not make a key (see
`src.identity.make_key`).
"""

from pathlib import Path

from src import private_file

ROOT = Path(__file__).resolve().parent.parent


def make(root: Path = ROOT) -> bool:
    """Copy `.env.example` to `.env` when there is none; say whether it did."""
    target = root / ".env"
    if target.exists():
        return False
    example = (root / ".env.example").read_bytes()
    private_file.prepare(target)
    # Line feeds only, whatever the example was checked out with.
    target.write_bytes(example.replace(b"\r\n", b"\n"))
    return True


def main() -> int:
    """Make `.env` when it is missing and say so."""
    if make():
        print(".env made from .env.example")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
