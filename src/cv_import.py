"""Add a folder of CV files to the pool through the running API.

`task cv-import -- FOLDER` sends each PDF, PNG or JPEG of a folder, one
after the other, to `POST /cvs/file` of the API (`task api`), the one way a
CV enters the application: every page is read by the OCR model, the
identity is separated and the rest is kept under a pseudonym. This module
is only the loop around that call:

- files are taken in name order; a file of another type is skipped and
  counted, a file over the size limit is not sent and counted as failed;
- a file the API refuses (broken, protected, too long, no text) is reported
  with the reason the API gave and the loop goes on;
- the loop stops when the API cannot be reached, when the pool is full (409)
  or after three answers in a row that the model is not available (503), so
  a model that was never downloaded costs three requests and not a thousand;
- a file already in the pool comes back `unchanged` and is not added twice.

What it prints: a line for each file with its number, the status, the
pseudonym, the pages and the seconds, and at the end the counts, the
reasons of the failures and the time. A file name can be a person's name,
so names are left out unless `--show-names` is given; the text of a CV and
the identity values are never printed (the API puts neither in an answer).

What it does not do: read a CV itself (the OCR model does, on the server),
send a text file (the application takes files only) or choose a pool: it
adds to the pool of the API it talks to.
"""

import argparse
import os
import sys
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

import httpx

import config

DEFAULT_URL = "http://127.0.0.1:8000"
URL_VARIABLE = "CITEHIRE_API"
# A page takes about 17 s on the OCR model and a CV may have five.
REQUEST_TIMEOUT_SECONDS = 600
# The types the API reads, by the ending of the file name; the API itself
# decides by the first bytes of the file.
TYPES = {
    ".pdf": "application/pdf",
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
}
STOP_AFTER_UNAVAILABLE = 3
REASON_CHARS = 100


@dataclass(frozen=True)
class Outcome:
    """What happened to one file."""

    # "added", "updated", "unchanged" or "failed".
    status: str
    pseudonym: str = ""
    pages: int = 0
    seconds: float = 0.0
    # The OCR model left a part of the file unread.
    partly_read: bool = False
    # A range of dates stands apart from every job: a job's years may be
    # unknown.
    dates_apart: bool = False
    # The HTTP code of a failure (None when the API could not be reached or
    # the file was not sent) and the reason in words.
    code: int | None = None
    reason: str = ""


@dataclass
class Summary:
    """The counts of a run."""

    total: int = 0
    skipped: int = 0
    counts: dict[str, int] = field(default_factory=dict)
    reasons: dict[str, int] = field(default_factory=dict)
    seconds: float = 0.0
    pages: int = 0
    stopped: str = ""

    @property
    def failed(self) -> int:
        """How many files did not go in."""
        return self.counts.get("failed", 0)


def find_files(folder: Path, recursive: bool) -> tuple[list[Path], int]:
    """List the CV files of a folder in name order and count the others."""
    pool = folder.rglob("*") if recursive else folder.glob("*")
    files, skipped = [], 0
    for path in sorted(pool):
        if not path.is_file():
            continue
        if path.suffix.lower() in TYPES:
            files.append(path)
        else:
            skipped += 1
    return files, skipped


def reason_of(reply: httpx.Response) -> str:
    """Take the reason the API gave, cut short; it holds no CV text."""
    try:
        detail = reply.json().get("detail", "")
    except ValueError:
        detail = ""
    if not isinstance(detail, str) or not detail:
        detail = reply.reason_phrase
    return detail[:REASON_CHARS]


def send_one(client: httpx.Client, path: Path) -> Outcome:
    """Send one file and read the API's answer."""
    size = path.stat().st_size
    if size > config.OCR_MAX_FILE_BYTES:
        return Outcome(
            "failed",
            reason=f"the file is over {config.OCR_MAX_FILE_BYTES} bytes "
            "(not sent)",
        )
    started = time.perf_counter()
    try:
        reply = client.post(
            "/cvs/file",
            content=path.read_bytes(),
            headers={"Content-Type": TYPES[path.suffix.lower()]},
        )
    except httpx.TransportError:
        return Outcome("failed", reason="the API cannot be reached")
    seconds = time.perf_counter() - started
    if reply.status_code != 200:
        return Outcome(
            "failed",
            seconds=seconds,
            code=reply.status_code,
            reason=reason_of(reply),
        )
    body = reply.json()
    return Outcome(
        body["status"],
        pseudonym=body["pseudonym"],
        pages=body.get("pages", 0),
        seconds=seconds,
        partly_read=body.get("partly_read", False),
        dates_apart=body.get("dates_apart", False),
    )


def stop_reason(outcome: Outcome, unavailable: int) -> str:
    """Tell why the loop must stop after this outcome, or give nothing."""
    if outcome.reason == "the API cannot be reached":
        return "the API cannot be reached"
    if outcome.code == 409:
        return "the pool is full"
    if unavailable >= STOP_AFTER_UNAVAILABLE:
        return (
            f"{STOP_AFTER_UNAVAILABLE} answers in a row said the reading "
            "model is not available (is deepseek-ocr downloaded?)"
        )
    return ""


def import_files(
    client: httpx.Client,
    files: list[Path],
    show_names: bool = False,
    out: Callable[[str], None] = print,
) -> Summary:
    """Send the files in turn and print a line for each; return the counts."""
    summary = Summary(total=len(files))
    unavailable = 0
    for number, path in enumerate(files, start=1):
        outcome = send_one(client, path)
        summary.counts[outcome.status] = (
            summary.counts.get(outcome.status, 0) + 1
        )
        summary.seconds += outcome.seconds
        summary.pages += outcome.pages
        label = f" {path.name}" if show_names else ""
        if outcome.status == "failed":
            summary.reasons[outcome.reason] = (
                summary.reasons.get(outcome.reason, 0) + 1
            )
            out(f"[{number}/{len(files)}] failed: {outcome.reason}{label}")
        else:
            out(
                f"[{number}/{len(files)}] {outcome.status} "
                f"{outcome.pseudonym}, {outcome.pages} page(s), "
                f"{outcome.seconds:.1f} s{label}"
                + (
                    ", read only in part: check the file"
                    if outcome.partly_read
                    else ""
                )
                + (
                    ", dates apart from their jobs: check the years"
                    if outcome.dates_apart
                    else ""
                )
            )
        unavailable = unavailable + 1 if outcome.code == 503 else 0
        summary.stopped = stop_reason(outcome, unavailable)
        if summary.stopped:
            break
    return summary


def report(summary: Summary, sent: int) -> list[str]:
    """Write the end of a run: counts, reasons and time."""
    done = sum(
        summary.counts.get(s, 0) for s in ("added", "updated", "unchanged")
    )
    lines = [
        "",
        f"{summary.total} files found, {sent} processed, "
        f"{summary.skipped} skipped (other types).",
        f"added {summary.counts.get('added', 0)}, "
        f"updated {summary.counts.get('updated', 0)}, "
        f"already in the pool {summary.counts.get('unchanged', 0)}, "
        f"failed {summary.failed}.",
    ]
    for reason, number in sorted(
        summary.reasons.items(), key=lambda item: -item[1]
    ):
        lines.append(f"  failed x{number}: {reason}")
    if done:
        lines.append(
            f"{summary.pages} page(s) in {summary.seconds:.0f} s, "
            f"{summary.seconds / done:.1f} s a file."
        )
    if summary.stopped:
        lines.append(f"Stopped early: {summary.stopped}.")
    return lines


def main(argv: list[str] | None = None) -> int:
    """Run the import; the exit code is 1 when a file did not go in."""
    cli = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    cli.add_argument("folder", type=Path, help="the folder of CV files")
    cli.add_argument(
        "--url",
        default=os.environ.get(URL_VARIABLE, DEFAULT_URL),
        help="the API (default: %(default)s)",
    )
    cli.add_argument("--recursive", action="store_true")
    cli.add_argument(
        "--limit", type=int, default=0, help="send at most this many files"
    )
    cli.add_argument(
        "--show-names",
        action="store_true",
        help="print file names (they can be people's names)",
    )
    cli.add_argument(
        "--dry-run", action="store_true", help="list counts, send nothing"
    )
    args = cli.parse_args(argv)
    if not args.folder.is_dir():
        print(f"not a folder: {args.folder}")
        return 2
    files, skipped = find_files(args.folder, args.recursive)
    if args.limit:
        files = files[: args.limit]
    if not files:
        print("no PDF, PNG or JPEG files found")
        return 2
    if args.dry_run:
        print(f"{len(files)} files would be sent, {skipped} skipped.")
        return 0
    with httpx.Client(
        base_url=args.url, timeout=REQUEST_TIMEOUT_SECONDS
    ) as client:
        summary = import_files(client, files, args.show_names)
    summary.skipped = skipped
    sent = sum(summary.counts.values())
    print("\n".join(report(summary, sent)))
    return 1 if summary.failed or summary.stopped else 0


if __name__ == "__main__":
    sys.exit(main())
