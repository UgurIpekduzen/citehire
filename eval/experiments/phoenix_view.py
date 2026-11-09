"""Show the traces Phoenix has stored, as a tree in the terminal.

It reads the spans through the Phoenix REST API and draws each project as
an indented tree with a bar per span, scaled to the length of the trace,
and the span's attributes underneath.

A value that looks like an e-mail address or a phone number is hidden
unless the run is started with --reveal, so that the viewer cannot print
identity by accident.

Run with Phoenix up: `uv run python -m eval.experiments.phoenix_view`,
optionally followed by project names.
"""

import argparse
import sys
import urllib.error
from datetime import datetime

from eval.experiments.phoenix_check import (
    EMAIL_PATTERN,
    PHONE_PATTERN,
    http,
    stored_spans,
)

BAR_WIDTH = 32
NAME_WIDTH = 28
HIDDEN = "[hidden: looks like identity]"
REVEALED_MARK = "  <- looks like identity"


def parse_time(text: str) -> datetime:
    """Read a timestamp from the Phoenix API."""
    return datetime.fromisoformat(text)


def format_duration(seconds: float) -> str:
    """Write a duration in the unit that fits it."""
    if seconds < 1e-3:
        return f"{seconds * 1e6:.0f} µs"
    if seconds < 1:
        return f"{seconds * 1e3:.1f} ms"
    return f"{seconds:.2f} s"


def looks_like_identity(text: str) -> bool:
    """Tell whether a text holds something shaped like an e-mail or phone."""
    return bool(EMAIL_PATTERN.search(text) or PHONE_PATTERN.search(text))


def children_of(spans: list[dict]) -> dict[str | None, list[dict]]:
    """Group spans under their parent, oldest first.

    A span whose parent is not stored is filed under None, like a root.
    """
    stored = {span["context"]["span_id"] for span in spans}
    groups: dict[str | None, list[dict]] = {}
    for span in sorted(spans, key=lambda s: s["start_time"]):
        parent = span["parent_id"] if span["parent_id"] in stored else None
        groups.setdefault(parent, []).append(span)
    return groups


def bar(start: float, end: float, begin: float, finish: float) -> str:
    """Draw one span as a bar inside the track of the whole trace.

    Args:
        start: When the span began, in seconds.
        end: When the span ended, in seconds.
        begin: When the trace began.
        finish: When the trace ended.

    Returns:
        A track of BAR_WIDTH characters with the span filled in.
    """
    length = max(finish - begin, 1e-9)
    left = int((start - begin) / length * BAR_WIDTH)
    width = max(1, round((end - start) / length * BAR_WIDTH))
    left = min(left, BAR_WIDTH - 1)
    width = min(width, BAR_WIDTH - left)
    return "░" * left + "█" * width + "░" * (BAR_WIDTH - left - width)


def attribute_lines(span: dict, depth: int, reveal: bool) -> list[str]:
    """Write a span's attributes, hiding values that look like identity."""
    lines = []
    for key, value in sorted(span["attributes"].items()):
        text = str(value)
        if looks_like_identity(text):
            text = text + REVEALED_MARK if reveal else HIDDEN
        lines.append(f"{'  ' * (depth + 2)}{key} = {text}")
    return lines


def render(spans: list[dict], reveal: bool = False) -> list[str]:
    """Draw the spans of one project as a tree.

    Args:
        spans: The spans as the Phoenix API returns them.
        reveal: Show values that look like identity instead of hiding them.

    Returns:
        The lines to print.
    """
    groups = children_of(spans)
    starts = [parse_time(s["start_time"]).timestamp() for s in spans]
    ends = [parse_time(s["end_time"]).timestamp() for s in spans]
    begin, finish = min(starts), max(ends)
    lines: list[str] = []
    pending = [(span, 0) for span in reversed(groups.get(None, []))]
    while pending:
        span, depth = pending.pop()
        start = parse_time(span["start_time"]).timestamp()
        end = parse_time(span["end_time"]).timestamp()
        name = ("  " * depth + span["name"]).ljust(NAME_WIDTH)
        track = bar(start, end, begin, finish)
        lines.append(f"{name} {track} {format_duration(end - start)}")
        lines.extend(attribute_lines(span, depth, reveal))
        kids = groups.get(span["context"]["span_id"], [])
        pending.extend((kid, depth + 1) for kid in reversed(kids))
    return lines


def project_names() -> list[str]:
    """List the projects Phoenix knows."""
    return [project["name"] for project in http("GET", "/v1/projects")["data"]]


def main(argv: list[str]) -> int:
    """Print every named project, or every project that holds spans."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("projects", nargs="*", help="projects to show")
    parser.add_argument(
        "--reveal",
        action="store_true",
        help="show values that look like identity",
    )
    args = parser.parse_args(argv)
    shown = 0
    for name in args.projects or project_names():
        try:
            spans = stored_spans(name)
        except urllib.error.HTTPError:
            print(f"{name}: not found in Phoenix", file=sys.stderr)
            continue
        if not spans:
            continue
        traces = len({s["context"]["trace_id"] for s in spans})
        print(f"{name}  ({len(spans)} spans, {traces} trace)")
        print("\n".join(render(spans, args.reveal)))
        print()
        shown += 1
    if not shown:
        print("no spans stored in Phoenix", file=sys.stderr)
    return 0 if shown else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
