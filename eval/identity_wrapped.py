"""Values broken over lines: are they still cut, and is anything else.

A narrow column breaks lines in the middle of an address. Every recogniser of
the identity rules looked at one line at a time (found on 2026-11-28). The
made-up CVs of the held-out sets are wrapped here at several line widths and
separated by the rules alone, with the reading across lines on and off. A
value is judged against what the rules cut when the CV was not wrapped: what
was gone then must be gone now.

Expectations, written on 2026-11-28 before the first run:

- of the addresses the rules remove on one line, nothing is back in at least
  95 wrappings in 100 with the reading across lines, fewer without it;
- of the e-mail addresses, nothing is back in any wrapping where the line
  breaks beside the at sign or a dot (a word cut anywhere else by a width is
  not what a page does and is counted apart);
- the reading across lines removes no word that is not part of the address
  or the e-mail address, and no listed date is lost.

Run `task eval-identity-wrapped` (no model, a few seconds); it writes
`eval/results/identity_wrapped.md` (counts, no value). The sets are under
data/ (git-ignored): `eval/identity_unseen.py` made them.

What this does not do: try the tagger, or breaks a real page makes that a
width does not.
"""

import re
import sys
import textwrap
from collections import Counter
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

from eval import identity_unseen as unseen
from src.identity import detect

REPORT_PATH = Path(__file__).parent / "results" / "identity_wrapped.md"
# Characters to a line: a narrow side column up to a page of one column.
WIDTHS = (18, 24, 30, 40, 60)


def entries() -> list[dict]:
    """The made-up CVs of every held-out set."""
    rows = []
    for number in range(1, unseen.ROUNDS + 1):
        rows += unseen.entries_of(
            '{"cvs": ' + unseen.set_path(number).read_text("utf-8") + "}"
        )
    return rows + unseen.pasted("gemini")


def wrapped(text: str, width: int) -> str:
    """A text with every line broken at a width, words kept whole."""
    lines = []
    for line in text.split("\n"):
        lines += textwrap.wrap(
            line, width, break_long_words=False, break_on_hyphens=False
        ) or [""]
    return "\n".join(lines)


def words(text: str) -> Counter:
    """The words and figures of a text, case and accents aside."""
    return Counter(re.findall(r"\w+", unseen.fold(text)))


@contextmanager
def line_by_line() -> Iterator[None]:
    """Switch the reading across lines off, for the comparison."""
    size, emails = detect.WRAP_LINES, detect.take_wrapped_emails
    detect.WRAP_LINES = 1
    detect.take_wrapped_emails = no_wrapped_emails
    try:
        yield
    finally:
        detect.WRAP_LINES, detect.take_wrapped_emails = size, emails


def no_wrapped_emails(text: str) -> tuple[str, list[str]]:
    """Stands for `take_wrapped_emails` when it is switched off."""
    return text, []


def back(entry: dict, key: str, plain: str, content: str) -> bool:
    """Tell whether a part of a value gone from `plain` is in `content`.

    The parts are the value's words that the unwrapped separation removed,
    counted, so a city the CV also names elsewhere does not count.
    """
    removed = words(entry["text"]) - words(plain)
    parts = words(entry[key]) & removed
    left = words(content) - words(plain)
    return bool(parts & left)


def judged(entry: dict, width: int) -> Counter:
    """What one wrapping of a CV keeps and loses, with and without."""
    counts: Counter = Counter()
    text = wrapped(entry["text"], width)
    plain = detect.separate(entry["text"]).content
    with line_by_line():
        before = detect.separate(text).content
    after = detect.separate(text).content
    for key in ("address", "email"):
        if not unseen.written(entry[key], entry["text"]):
            continue
        # Only what the rules remove from the CV as written can come back.
        if not words(entry[key]) & (words(entry["text"]) - words(plain)):
            continue
        counts[f"{key}: wrappings"] += 1
        counts[f"{key}: back, line by line"] += back(entry, key, plain, before)
        counts[f"{key}: back, across lines"] += back(entry, key, plain, after)
    own = words(entry["address"]) + words(entry["email"])
    newly = words(before) - words(after)
    counts["other words removed"] += sum(
        n for word, n in newly.items() if word not in own
    )
    counts["dates lost"] += len(
        set(unseen.lost_dates({**entry, "text": text}, after))
        - set(unseen.lost_dates({**entry, "text": text}, before))
    )
    return counts


def report(rows: list[dict]) -> str:
    """Write the counts by line width."""
    lines = [
        "# Identity separation: values broken over lines",
        "",
        f"`eval/identity_wrapped.py`, {len(rows)} made-up CVs wrapped at "
        "each width, rules alone. The expectations are in the module and "
        "were written before the first run.",
        "",
        "| Width | Addresses | Part back, line by line | Part back, across "
        "lines | E-mails | Part back, line by line | Part back, across lines "
        "| Other words removed | Dates lost |",
        "|---|---|---|---|---|---|---|---|---|",
    ]
    for width in WIDTHS:
        total: Counter = Counter()
        for entry in rows:
            total += judged(entry, width)
        lines.append(
            f"| {width} | {total['address: wrappings']} | "
            f"{total['address: back, line by line']} | "
            f"{total['address: back, across lines']} | "
            f"{total['email: wrappings']} | "
            f"{total['email: back, line by line']} | "
            f"{total['email: back, across lines']} | "
            f"{total['other words removed']} | {total['dates lost']} |"
        )
    lines += [
        "",
        "## Limits",
        "",
        "- Wrapping at a width keeps words whole; an e-mail address, one "
        "word, is therefore not broken here (the tests break it).",
        "- Only values the rules remove from the CV as written are judged.",
        "- The tagger is not run.",
        "",
    ]
    return "\n".join(lines)


def main() -> int:
    """Write the report."""
    text = report(entries())
    REPORT_PATH.write_text(text, encoding="utf-8")
    print(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
