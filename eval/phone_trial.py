"""Trial: does the `phonenumbers` library find phones the rules miss?

The identity separation finds phone numbers with its own pattern
(`detect.phone_matches`). Google's `libphonenumber`, ported to Python as
`phonenumbers`, knows the numbering rules of every country. This trial runs
both over the same made-up texts and asks: which numbers does each cut
whole, and what does each cut that is no phone, a date above all.

Candidates: A the rules, B the library alone (leniency POSSIBLE, so a
made-up number need not be valid; region hint TR), C both, a number going
when either finds it.

The rule decided before the run: C is taken only if it cuts more of the
numbers than A **and** loses no date that A keeps.

What this does not do: say how real CVs write numbers (the list is written
by the same author as the rules), or try the library's other uses. The
library is not a dependency of the project: it is loaded for this run only.

Run: `uv run --with phonenumbers python -m eval.phone_trial` (writes
`eval/results/phone_trial.md`; needs the network once, to fetch the
package; no model).
"""

import importlib.metadata
import socket
import sys
import time
from collections import Counter
from pathlib import Path

from eval import golden, identity_second_pass
from src.identity import detect

REPORT_PATH = Path(__file__).parent / "results" / "phone_trial.md"
REGION = "TR"

# Every number is made up; the GB and US ones are in ranges kept for fiction.
# (country, how it is written)
NUMBERS = (
    ("TR", "532 201 45 67"),
    ("TR", "0532 201 45 67"),
    ("TR", "+90 532 201 45 67"),
    ("TR", "0090 532 201 45 67"),
    ("TR", "+90 (532) 201 45 67"),
    ("TR", "0532-201-45-67"),
    ("TR", "0532.201.45.67"),
    ("TR", "0532/201/45/67"),
    ("TR", "0532_201_45_67"),
    ("TR", "05322014567"),
    ("TR", "(0532) 201 4567"),
    ("TR", "+905322014567"),
    ("TR", "0212 345 67 89"),
    ("TR", "+90 212 345 67 89"),
    ("TR", "0 (532) 201 45 67"),
    ("DE", "+49 170 1234567"),
    ("DE", "0170/1234567"),
    ("DE", "030 12345678"),
    ("DE", "+49 (0)30 1234567"),
    ("GB", "+44 7700 900123"),
    ("GB", "07700 900123"),
    ("GB", "020 7946 0958"),
    ("US", "(212) 555-0148"),
    ("US", "212.555.0148"),
    ("US", "+1 212 555 0148"),
    ("US", "1-212-555-0148"),
    ("DK", "+45 32 12 34 56"),
    ("DK", "32 12 34 56"),
    ("HK", "+852 2345 6789"),
    ("HK", "2345 6789"),
)
# Where a CV writes a number; the last one ends with spaces, as the OCR
# model leaves them.
CONTEXTS = (
    "Tel: {n}",
    "someone@example.com | {n} | Ankara",
    "You can reach me on {n} after work.",
    "Phone\n{n}  ",
)
# Lines with numbers that are no phone.
NOT_PHONES = (
    "Backend Developer, 03/2013 - 09.2014",
    "Analyst, May 2019 - May 2021",
    "BSc, 2009-2013",
    "2015 - 2019, 2021 - 2023",
    "01.2019 - 03.2023",
    "11.2013 - 2014",
    "2013-04.2015 (contract)",
    "Certificates 2019, 2020, 2021",
    "Born digital: version 2.14.1990",
    "Team of 12, 3 years, 40 stores",
    "Managed a budget of 1 200 000 TRY",
    "Revenue grew from 250000 to 1750000",
    "Order number 4500123987",
    "Tax number 123 456 78 90",
    "IBAN TR33 0006 1005 1978 6457 8413 26",
    "ISBN 978-3-16-148410-0",
    "ISO 27001:2013 and ISO 9001:2015",
    "Server 192.168.100.200",
    "Postal code 34710",
    "Student number 2015510042",
    "Reached 99.95 percent uptime in 2022",
    "Patent US 10,123,456 B2",
    "Handled 15 000 - 20 000 tickets a year",
    "Port range 8000-8100",
)


class NoNetworkError(Exception):
    """Something tried to open a connection during the measurement."""


class ClosedSocket(socket.socket):
    """A socket that refuses to connect."""

    def connect(self, address) -> None:
        """Refuse every connection."""
        raise NoNetworkError(str(address))


def rule_spans(text: str) -> list[tuple[int, int]]:
    """Where the rules of the separation find a phone."""
    return detect.phone_spans(text)


def library_spans(text: str) -> list[tuple[int, int]]:
    """Where the library finds a number it holds possible."""
    import phonenumbers

    matcher = phonenumbers.PhoneNumberMatcher(
        text, REGION, leniency=phonenumbers.Leniency.POSSIBLE
    )
    return [(m.start, m.end) for m in matcher]


def both_spans(text: str) -> list[tuple[int, int]]:
    """Where either of the two finds a number."""
    return rule_spans(text) + library_spans(text)


CANDIDATES = (
    ("A rules", rule_spans),
    ("B library", library_spans),
    ("C both", both_spans),
)


def covered(spans: list[tuple[int, int]]) -> set[int]:
    """The positions the spans take."""
    return {i for start, end in spans for i in range(start, end)}


def outcome(text: str, number: str, spans: list[tuple[int, int]]) -> str:
    """Say whether a number went whole, in part or not at all."""
    start = text.index(number)
    digits = {start + i for i, c in enumerate(number) if c.isdigit()}
    taken = digits & covered(spans)
    if taken == digits:
        return "whole"
    return "part" if taken else "left"


def positives(find) -> tuple[Counter, dict[str, list[str]]]:
    """Run every number in every context."""
    counts: Counter = Counter()
    missed: dict[str, list[str]] = {}
    for country, number in NUMBERS:
        for context in CONTEXTS:
            text = context.format(n=number)
            got = outcome(text, number, find(text))
            counts[got] += 1
            counts[(country, got)] += 1
            if got != "whole":
                missed.setdefault(number, []).append(got)
    return counts, missed


def clean_texts() -> list[str]:
    """Texts that hold no phone: the lines above and the earlier sets."""
    texts = list(NOT_PHONES)
    texts += [
        c["after_rules"]
        for c in identity_second_pass.build_cases()
        if c["what"] in ("format set", "kaggle")
    ]
    texts += [t for e in golden.load() if (t := golden.text_of(e))]
    return texts


def false_cuts(find, texts: list[str]) -> tuple[list[str], int]:
    """What was cut from texts with no phone, and how many dates it took."""
    cut, dates = [], 0
    for text in texts:
        taken = covered(find(text))
        if not taken:
            continue
        cut += [text[s:e] for s, e in find(text)]
        dates += sum(
            bool(taken & set(range(*m.span())))
            for m in detect.WORK_DATE.finditer(text)
        )
    return cut, dates


def report() -> str:
    """Run the three candidates and write what each did."""
    texts = clean_texts()
    version = importlib.metadata.version("phonenumbers")
    meta = importlib.metadata.metadata("phonenumbers")
    licence = meta.get("License-Expression") or meta.get("License") or "?"
    needs = importlib.metadata.requires("phonenumbers") or []
    total = len(NUMBERS) * len(CONTEXTS)
    lines = [
        "# Phone numbers: our rules and the `phonenumbers` library",
        "",
        f"`eval/phone_trial.py`. Library {version}, licence: {licence}, "
        f"dependencies: {', '.join(needs) or 'none'}. Every number is made "
        "up; connections were refused while it ran.",
        "",
        f"## Numbers to cut ({len(NUMBERS)} spellings in {len(CONTEXTS)} "
        f"places, {total} texts)",
        "",
        "| Candidate | Whole | In part | Left | ms a text |",
        "|---|---|---|---|---|",
    ]
    results = {}
    for name, find in CANDIDATES:
        started = time.perf_counter()
        counts, missed = positives(find)
        seconds = time.perf_counter() - started
        cut, dates = false_cuts(find, texts)
        results[name] = (counts, missed, cut, dates)
        lines.append(
            f"| {name} | {counts['whole']} | {counts['part']} | "
            f"{counts['left']} | {seconds / total * 1000:.2f} |"
        )
    lines += ["", "By country (texts cut whole):", ""]
    countries = list(dict.fromkeys(c for c, _ in NUMBERS))
    lines += [
        "| Candidate | " + " | ".join(countries) + " |",
        "|---" * (len(countries) + 1) + "|",
    ]
    for name, (counts, *_) in results.items():
        cells = []
        for country in countries:
            whole = counts[(country, "whole")]
            all_ = sum(counts[(country, k)] for k in ("whole", "part", "left"))
            cells.append(f"{whole}/{all_}")
        lines.append(f"| {name} | " + " | ".join(cells) + " |")
    lines += ["", "Spellings not cut whole everywhere:", ""]
    for name, (_, missed, *_) in results.items():
        shown = "; ".join(f"`{n}` x{len(v)}" for n, v in missed.items())
        lines.append(f"- {name}: {shown or 'none'}")
    lines += [
        "",
        f"## Texts with no phone ({len(texts)})",
        "",
        "| Candidate | Stretches cut | Dates touched | Examples |",
        "|---|---|---|---|",
    ]
    for name, (_, _, cut, dates) in results.items():
        examples = ", ".join(f"`{c}`" for c in list(dict.fromkeys(cut))[:8])
        lines.append(f"| {name} | {len(cut)} | {dates} | {examples} |")
    a, c = results["A rules"], results["C both"]
    taken = c[0]["whole"] > a[0]["whole"] and c[3] <= a[3]
    lines += [
        "",
        "## The rule decided before the run",
        "",
        f"C cuts {c[0]['whole']} whole against {a[0]['whole']} for A and "
        f"touches {c[3]} dates against {a[3]}: "
        + ("the library would be taken." if taken else "it is not taken."),
        "",
        "## Limits",
        "",
        "- The first run (2026-11-27) found the rules losing dates and "
        "numbers too; they were changed with this list in view, so the A row "
        "is no longer a count on unseen cases (the first run is in the "
        "history).",
        "- The numbers and lines are written by the author of the rules.",
        "- Region hint TR: another hint changes what the library finds in a "
        "number with no code.",
        "- A cut is judged on the digits; one run on one machine.",
        "",
    ]
    return "\n".join(lines)


def main() -> int:
    """Close the network and write the report."""
    socket.socket = ClosedSocket
    REPORT_PATH.write_text(report(), encoding="utf-8")
    print(REPORT_PATH.read_text(encoding="utf-8"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
