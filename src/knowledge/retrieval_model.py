"""Tell whether the retrieval model's files are there and whole.

The status page and the download read this, and `python -m
src.knowledge.retrieval_model` (the last step of `task pull-model`) fetches
the files; `src/knowledge/e5.py` loads and fetches them and is left as it is,
because a change to it moves the judgement stamp. Here a file is `ready` when
it has its pinned size and its pinned sha256, `damaged` when it is there with
another size or hash, and `missing` when no file is there or some are not.

The hash of 470 MB is read once for each state of a file (its size and
modification time) and kept, so the status page, which asks every few
seconds, does not read the file each time.

What this does not do: load the model, or change a file it was not asked to
fetch (`clear_damaged` deletes a damaged one, so a file that is the right
size but another content is fetched again).
"""

import sys
import threading
from pathlib import Path

import config
from src.knowledge import e5

_LOCK = threading.Lock()
# (path, size, modification time) -> whether the sha256 matched.
_CHECKED: dict[tuple[Path, int, int], bool] = {}


def hash_matches(path: Path, want: str) -> bool:
    """Tell whether a file has its pinned sha256, reading it once a state."""
    info = path.stat()
    key = (path, info.st_size, info.st_mtime_ns)
    with _LOCK:
        if key not in _CHECKED:
            _CHECKED[key] = e5.sha256_of(path) == want
        return _CHECKED[key]


def damaged_files(folder: Path | None = None) -> list[str]:
    """Name the files that are there with the wrong size or hash."""
    base = folder or config.EMBED_DIR
    found = []
    for name, (want, size) in config.EMBED_FILES.items():
        path = base / name
        if not path.is_file():
            continue
        if path.stat().st_size != size or not hash_matches(path, want):
            found.append(name)
    return found


def state(folder: Path | None = None) -> str:
    """Return `ready`, `missing` or `damaged`."""
    base = folder or config.EMBED_DIR
    if damaged_files(base):
        return "damaged"
    return "ready" if e5.is_ready(base) else "missing"


def clear_damaged(folder: Path | None = None) -> list[str]:
    """Delete the damaged files so the download fetches them again."""
    base = folder or config.EMBED_DIR
    gone = damaged_files(base)
    for name in gone:
        (base / name).unlink(missing_ok=True)
    return gone


def download(
    folder: Path | None = None, opener: e5.Open | None = None
) -> None:
    """Fetch what is missing or damaged, a line for each tenth of a file.

    Raises:
        e5.EmbedError: If a fetched file does not match its pinned hash.
        OSError: If the files cannot be fetched or written.
    """
    base = folder or config.EMBED_DIR
    clear_damaged(base)
    shown = None
    for line in e5.fetch(base, opener):
        if "digest" not in line:
            continue
        step = (line["digest"], line["completed"] * 10 // line["total"])
        if step != shown:
            print(f"{step[0]}: {step[1] * 10}%", flush=True)
            shown = step
    print("retrieval model: ready")


def main() -> int:
    """Run the download; 1 with the reason when it fails."""
    try:
        download()
    except (e5.EmbedError, OSError) as error:
        print(f"retrieval model: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
