"""The unseen sets once more, as the application gets a CV: from page images.

`identity_unseen.py` judges plain text. The application takes a file and
reads every page with the OCR model, which breaks lines its own way and can
misread a value. Here the CVs of the last round and of the other author's set
are drawn as image-only PDFs (one and two columns), read, separated and
judged by the same judge.

Expectations, written on 2026-11-27 before the first page was read:

- of the values the OCR model read letter for letter: the same as for text
  (identity given: no name, e-mail, phone or street address left, no listed
  date lost; guessed: no e-mail, phone or address left, no date lost);
- a value it did not read letter for letter is not judged that way. It is
  counted, and so is how often something close to a misread name or e-mail
  address is still in the content: a given value cannot be cut where it was
  read wrong. No number is promised for this.

The sets are no longer unseen as text; what is new here is the pages. Steps,
each printing progress: `read` (needs `task up` and the GPU; the model is
unloaded after), then `report` (needs `task tagger`), which writes
`eval/results/identity_unseen_ocr.md` (counts and ids, no value).

What this does not do: stand for a real scan (clean render, one font), or
find a misread value that was changed past recognising.
"""

import argparse
import difflib
import json
import re
import sys
import time
from collections import Counter
from collections.abc import Callable

from eval import format_pdf, progress
from eval import identity_unseen as unseen
from src.identity import tagger
from src.knowledge import ocr

SOURCES = ("set_4", "gemini")
PAGES_PATH = unseen.WORK / "ocr.json"
REPORT_PATH = unseen.RESULTS / "identity_unseen_ocr.md"
# How alike a word of the content must be to a word of a value that was
# misread, to count as that value still there.
ALIKE = 0.75
FIELDS = ("name", "email", "phone", "address")


def entries() -> list[dict]:
    """The CVs of the last round and of the pasted set."""
    rows = json.loads(unseen.set_path(4).read_text(encoding="utf-8"))
    rows = [{**r, "id": f"4-{r['id']}"} for r in rows]
    return rows + unseen.pasted("gemini")


def read(reader: Callable[[bytes], str]) -> list[dict]:
    """Draw every CV in both layouts and read the pages back."""
    jobs = [(e, layout) for e in entries() for layout in format_pdf.LAYOUTS]
    rows = []
    started = time.monotonic()
    for done, (entry, layout) in enumerate(jobs, 1):
        try:
            text = reader(format_pdf.make_pdf(entry["text"], layout))
        except ocr.OcrError:
            text = None
        rows.append({**entry, "layout": layout, "ocr": text})
        PAGES_PATH.write_text(
            json.dumps(rows, ensure_ascii=False), encoding="utf-8"
        )
        progress.show("unseen ocr", done, len(jobs), started)
    return rows


def close_to(value: str, content: str) -> bool:
    """Tell whether a word of the content looks like a word of the value."""
    words = [w for w in re.findall(r"\w+", unseen.fold(value)) if len(w) >= 4]
    seen = set(re.findall(r"\w+", unseen.fold(content)))
    return any(
        difflib.get_close_matches(word, seen, n=1, cutoff=ALIKE)
        for word in words
    )


def misread(row: dict, contents: dict[str, tuple[str, str]]) -> Counter:
    """Count the values the model did not read, and what is left of them."""
    counts: Counter = Counter()
    for field in FIELDS:
        if not unseen.written(row[field], row["text"]):
            continue
        if unseen.written(row[field], row["ocr"]):
            continue
        counts[f"misread {field}"] += 1
        if field in ("name", "email"):
            value = row[field].split("@")[0]
            for path, (content, _) in contents.items():
                counts[f"{path}: misread {field}, close one left"] += close_to(
                    value, content
                )
    return counts


def judge_pages(
    rows: list[dict], tag: Callable[[str], list[dict]]
) -> tuple[Counter, dict[str, list[str]], Counter]:
    """Separate and judge every page text.

    Returns:
        The counts of the judge, the ids that broke an expectation by what
        they broke, and the counts of what the model did not read.
    """
    total: Counter = Counter()
    failed: dict[str, list[str]] = {}
    unread: Counter = Counter()
    for row in rows:
        if row["ocr"] is None:
            unread["pages not read"] += 1
            continue
        # The judge reads "written" against the text the separation got.
        seen = {**row, "text": row["ocr"]}
        contents = unseen.separate_all(seen, tag)
        counts = unseen.judge(seen, contents)
        total += counts
        for key in unseen.failures(counts):
            failed.setdefault(key, []).append(f"{row['id']}/{row['layout']}")
        unread += misread(row, contents)
    return total, failed, unread


def report(
    total: Counter, failed: dict[str, list[str]], unread: Counter, head: str
) -> str:
    """Write the counts; ids only, no value."""
    paths = ("given", "guessed", "tagger")
    lines = [
        "# Identity separation: the unseen sets read from page images",
        "",
        f"`eval/identity_unseen_ocr.py`, {head}. Every value is made up. The "
        "expectations are in the module and were written before the first "
        "page was read.",
        "",
        "## Values the OCR model read letter for letter",
        "",
        "| What | " + " | ".join(paths) + " |",
        "|---" * (len(paths) + 1) + "|",
    ]
    for key in (
        "cvs",
        "name left",
        "name left, held back",
        "email left",
        "phone left",
        "dates lost",
        "addresses",
        "address left",
    ):
        cells = " | ".join(str(total[f"{p}: {key}"]) for p in paths)
        lines.append(f"| {key} | {cells} |")
    lines += [
        "",
        "## Values it did not read letter for letter",
        "",
        f"Pages not read: {unread['pages not read']}. Misread: "
        + ", ".join(f"{f} {unread[f'misread {f}']}" for f in FIELDS)
        + ".",
        "",
        "| Something close still there | " + " | ".join(paths) + " |",
        "|---" * (len(paths) + 1) + "|",
    ]
    for field in ("name", "email"):
        cells = " | ".join(
            str(unread[f"{p}: misread {field}, close one left"]) for p in paths
        )
        lines.append(f"| misread {field} | {cells} |")
    lines += ["", "## Against the expectations", ""]
    if not failed:
        lines.append("Every expectation held.")
    for key, ids in sorted(failed.items()):
        lines.append(f"- {key}: {', '.join(ids)}")
    lines += [
        "",
        "## Limits",
        "",
        "- The sets were already judged as text and the rules changed after "
        "some of that; only the pages are new.",
        "- A clean render in one font: a real scan is worse.",
        "- A misread value changed past recognising is not seen.",
        "",
    ]
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    """Read the pages or judge them."""
    cli = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    cli.add_argument("command", choices=("read", "report"))
    args = cli.parse_args(argv)
    if args.command == "read":
        read(lambda pdf: ocr.read_cv(pdf).text)
        ocr.unload_model()
        return 0
    rows = json.loads(PAGES_PATH.read_text(encoding="utf-8"))
    total, failed, unread = judge_pages(rows, tagger.ask)
    head = f"{len(rows)} pages texts, code {unseen.code_state()}"
    text = report(total, failed, unread, head)
    REPORT_PATH.write_text(text, encoding="utf-8")
    print(text)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
