"""Does the judge give the same content another status in another shape.

Found on 2026-11-29: the same content got other statuses when only its line
breaks changed (5 of 240) and when the marks of its headings were taken off
(1 cell of 144, the same three times), while the same text judged again got
the same ones. A ranking that hangs on how a file was drawn or read is not
about the candidate.

The CVs are the standard and mixed shapes of the format set, whose expected
statuses are known. Each is judged as it is and in other forms that keep
every word and change only the shape (`FORMS`), as the application judges
(the second question on). A form is held against the CV as it is, and
against the expected statuses.

Expectations, written on 2026-11-29 before the first run:

- the same text judged again changes nothing;
- every other form changes some status, and each changes fewer than 5 cells
  in 100;
- wrapping at 40 characters changes more than any other form.

The first run found 2 changes in 1296, both one cell. The changes that
opened this had come from long CVs and requirements of years, so those were
added (`run --set long`): CVs of one person (`ocr_repeat.one_person`) and,
for each of the ten things a duty line is about, a requirement of three
years (`ocr_impact`). Also counted there: a met whose quote does not name
the thing, seen on requirements of years, which are not asked about again.
Expectations for it, written on 2026-11-29 before that run: the same text
again changes nothing; wrapping at 40 changes 1 cell in 100 or more; half
of the changes or more have a quote the check refused on one side; some
met answers carry a quote that does not name the thing.

One way to lessen it was tried (`--tidy`): the text put into one shape
before it is judged (`tidy`: wrapped sentences and cut dates joined with the
rules the years count uses, runs of spaces and repeated empty lines taken
out). Before the run it was checked, without a model, which forms come out
as the CV does: the spaced ones all do; the wrapped ones do not, as a line
wrapped before a capital letter cannot be told from a new line. Expectations,
written on 2026-11-30 before that run: no status changes between a CV and
its spaced form; the wrapped and reversed forms still change some; as many
cells are as expected as without it; the tidying itself moves 2 statuses at
most against the CV as it is, untidied.

The long set as it is had been judged before the change to how the years of
a thing are counted and its tidied run after it, so the two did not compare
the shapes alone. All four runs are made again with one code. Expectations,
written on 2026-11-30 before them: the same text again changes nothing in
either set; the format set changes 8 cells at most over its forms; no met
of the long set has a quote that does not name the thing; the long set
changes 12 cells at most over its forms; tidying does not take away half of
the changes or more on both sets, so the decision not to add it stands.

Steps: `task eval-judge-shape -- run` (needs `task up` and the GPU, about 20
minutes; progress lines for `task follow`), `-- run --set long` (about 20
minutes), then `-- report` writes `eval/results/judge_shape.md` (counts and
ids, no text). `-- run --tidy` and `-- run --set long --tidy` keep their
rows apart.

What this does not do: change words (a synonym, a typing error), or say
which of two differing statuses is right beyond the expected one.
"""

import argparse
import json
import re
import sys
import textwrap
import time
from collections.abc import Callable
from functools import partial
from pathlib import Path

from eval import format_set, ocr_impact, ocr_repeat, progress
from src.knowledge import experience, requirement_match
from src.sections import heading_kind

HERE = Path(__file__).parent
WORK = HERE.parent / "data" / "judge-shape"
ROWS_PATH = WORK / "rows.json"
LONG_PATH = WORK / "long.json"
LONG_PEOPLE = 12
LONG_FORMS = (
    "as it is",
    "again",
    "wrapped at 40",
    "no empty lines",
    "sections reversed",
)
REPORT_PATH = HERE / "results" / "judge_shape.md"
SHAPES = ("standard", "mixed")
BULLETS = ("- ", "• ", "* ", "· ")


def same(text: str) -> str:
    """The text as it is."""
    return text


def wrapped(width: int, text: str) -> str:
    """Long lines broken at a width, as a narrow column breaks them."""
    return "\n".join(
        "\n".join(textwrap.wrap(line, width, break_long_words=False))
        if line.strip()
        else ""
        for line in text.split("\n")
    )


def no_blank_lines(text: str) -> str:
    """Every empty line taken out."""
    return "\n".join(x for x in text.split("\n") if x.strip())


def spaced(text: str) -> str:
    """Two spaces after every line and empty lines doubled."""
    return "\n".join(f"{x}  " if x.strip() else "\n" for x in text.split("\n"))


def headings(change: Callable[[str], str], text: str) -> str:
    """The heading lines of a text changed, the rest left."""
    return "\n".join(
        change(x.strip()) if heading_kind(x) else x for x in text.split("\n")
    )


def bold(line: str) -> str:
    """A line marked bold."""
    return f"**{line}**"


def titled(line: str) -> str:
    """A heading in title case with a colon."""
    return f"{line.title()}:"


def bullets(mark: str, text: str) -> str:
    """Every bullet mark replaced by another, or taken off."""
    return "\n".join(
        mark + x[len(m) :]
        if (m := next((b for b in BULLETS if x.startswith(b)), ""))
        else x
        for x in text.split("\n")
    )


def parts(text: str) -> list[list[str]]:
    """The lines before the first heading, then one list a section."""
    found: list[list[str]] = [[]]
    for line in text.split("\n"):
        if heading_kind(line):
            found.append([])
        found[-1].append(line)
    return found


def reordered(text: str) -> str:
    """The sections in the opposite order, the top left where it is."""
    top, *sections = parts(text)
    blocks = [top, *sections[::-1]]
    return "\n\n".join(
        "\n".join(block).strip("\n") for block in blocks if block
    )


FORMS: dict[str, Callable[[str], str]] = {
    "as it is": same,
    "again": same,
    "wrapped at 40": partial(wrapped, 40),
    "wrapped at 70": partial(wrapped, 70),
    "no empty lines": no_blank_lines,
    "spaced out": spaced,
    "bold headings": partial(headings, bold),
    "title headings": partial(headings, titled),
    "other bullets": partial(bullets, "• "),
    "no bullets": partial(bullets, ""),
    "sections reversed": reordered,
}


def items() -> list[dict]:
    """The CVs of the format set this measurement judges."""
    return [i for i in format_set.read_items() if i["variant"] in SHAPES]


def tidy(text: str) -> str:
    """A CV's text in one shape: broken lines joined, spare space out.

    A line is joined to the one above only when the years count's rules say
    it is the rest of it (a cut sentence or range of dates) and the one
    above is no heading. A wrapped line that goes on with a capital cannot
    be told from a new line and stays.
    """
    joined: list[str] = []
    for line in text.split("\n"):
        line = re.sub(r" {2,}", " ", line).strip()
        before = joined[-1] if joined else ""
        if (
            before
            and line
            and not heading_kind(before)
            and (
                experience.broken_sentence(before, line)
                or experience.broken_range(before, line)
            )
        ):
            joined[-1] = f"{before} {line}"
        else:
            joined.append(line)
    out = [
        line
        for number, line in enumerate(joined)
        if line or (number and joined[number - 1])
    ]
    return "\n".join(out).strip()


def tidied(path: Path) -> Path:
    """Where the rows of a run on tidied texts are kept."""
    return path.with_name(f"{path.stem}_tidy.json")


def long_items() -> list[dict]:
    """Long CVs of one person, with a requirement of years for each thing."""
    return [
        {
            "id": f"{'recur' if recur else 'differ'}-{seed + 1:02d}",
            "variant": "long",
            "text": ocr_repeat.one_person(seed, recur),
            "requirements": ocr_impact.requirements(),
        }
        for recur in (True, False)
        for seed in range(LONG_PEOPLE)
    ]


def format_items() -> list[dict]:
    """The format set's CVs with their requirements and expected statuses."""
    return [
        {
            **item,
            "requirements": [
                format_set.requirement_of(c) for c in item["cells"]
            ],
        }
        for item in items()
    ]


def judged(
    item: dict, form: str, judge: Callable, tidy_it: bool = False
) -> list[dict]:
    """The cells of one CV in one form."""
    wanted = item["requirements"]
    text = FORMS[form](item["text"])
    result = judge(wanted, tidy(text) if tidy_it else text, review=True)
    cells = item.get("cells") or [{} for _ in wanted]
    return [
        {
            "id": f"{item['id']}-{item['variant']}",
            "form": form,
            "cell": number,
            "kind": cell.get("kind", "years"),
            "expected": cell.get("expected", ""),
            "status": str(given.status),
            "note": given.note,
            "names": names_it(requirement.skill, given.quote),
        }
        for number, (requirement, cell, given) in enumerate(
            zip(wanted, cells, result.judgements, strict=True)
        )
    ]


def names_it(thing: str, quote: str) -> bool:
    """Tell whether a quote holds the thing's own words ("the" aside)."""
    own = thing.casefold().removeprefix("the ")
    return own in " ".join(quote.casefold().split())


def run(judge: Callable, kind: str, tidy_it: bool = False) -> list[dict]:
    """Judge every CV of a set in every form and keep the statuses."""
    WORK.mkdir(parents=True, exist_ok=True)
    long = kind == "long"
    path = LONG_PATH if long else ROWS_PATH
    if tidy_it:
        path = tidied(path)
    forms = LONG_FORMS if long else tuple(FORMS)
    sources = long_items() if long else format_items()
    todo = [(item, form) for item in sources for form in forms]
    rows = []
    started = time.monotonic()
    for done, (item, form) in enumerate(todo, 1):
        rows += judged(item, form, judge, tidy_it)
        path.write_text(json.dumps(rows), encoding="utf-8")
        progress.show("judge shape", done, len(todo), started)
    return rows


def changed_cells(rows: list[dict], form: str) -> list[tuple[dict, dict]]:
    """Pairs of cells as it is and in a form whose statuses differ."""
    base = {(r["id"], r["cell"]): r for r in rows if r["form"] == "as it is"}
    return [
        (base[(r["id"], r["cell"])], r)
        for r in rows
        if r["form"] == form
        and base[(r["id"], r["cell"])]["status"] != r["status"]
    ]


def long_lines(rows: list[dict]) -> list[str]:
    """The long CVs: changes by form, refused quotes and unnamed mets."""
    forms = [f for f in LONG_FORMS if any(r["form"] == f for r in rows)]
    lines = [
        "",
        "## Long CVs and requirements of three years",
        "",
        "| Form | Cells | Changed | to met | from met | Changes with a "
        "refused quote on one side | Met | Met with a quote that does not "
        "name the thing |",
        "|---|---|---|---|---|---|---|---|",
    ]
    for form in forms:
        mine = [r for r in rows if r["form"] == form]
        moved = changed_cells(rows, form)
        refused = sum(
            any("quote not in CV" in r.get("note", "") for r in pair)
            for pair in moved
        )
        met = [r for r in mine if r["status"] == "met"]
        lines.append(
            f"| {form} | {len(mine)} | {len(moved)} | "
            f"{sum(b['status'] == 'met' for _, b in moved)} | "
            f"{sum(a['status'] == 'met' for a, _ in moved)} | {refused} | "
            f"{len(met)} | {sum(not r['names'] for r in met)} |"
        )
    return lines


def tidy_lines(sets: list[tuple[str, list[dict], list[dict]]]) -> list[str]:
    """Each set judged as it is against the same judged tidied."""
    lines = [
        "",
        "## With the text put into one shape first",
        "",
        "| Set | Judged | Changes between forms | in the wrapped and spaced "
        "forms | with sections reversed | As expected (CV as it is) | Moved "
        "by the tidying itself |",
        "|---|---|---|---|---|---|---|",
    ]
    wrapped_forms = ("wrapped at 40", "wrapped at 70", "spaced out")
    for name, plain, tidy_rows in sets:
        base = {
            (r["id"], r["cell"]): r["status"]
            for r in plain
            if r["form"] == "as it is"
        }
        for label, rows in (("as it is", plain), ("tidied", tidy_rows)):
            first = [r for r in rows if r["form"] == "as it is"]
            forms = {r["form"] for r in rows} - {"as it is", "again"}
            moved = {f: changed_cells(rows, f) for f in forms}
            expected = [r for r in first if r["expected"]]
            right = sum(r["status"] == r["expected"] for r in expected)
            own = sum(base[(r["id"], r["cell"])] != r["status"] for r in first)
            lines.append(
                f"| {name} | {label} | {sum(map(len, moved.values()))} | "
                f"{sum(len(moved.get(f, [])) for f in wrapped_forms)} | "
                f"{len(moved.get('sections reversed', []))} | "
                f"{f'{right}/{len(expected)}' if expected else '-'} | "
                f"{own if label == 'tidied' else '-'} |"
            )
    return lines


def read_rows(path: Path) -> list[dict]:
    """The rows kept at a path, none when there is no file."""
    return json.loads(path.read_text("utf-8")) if path.exists() else []


def report(rows: list[dict]) -> str:
    """Write the counts by form and kind; ids only, no text."""
    lines = [
        "# The judge on the same content in another shape",
        "",
        "`eval/judge_shape.py`, the standard and mixed CVs of the format "
        "set. The expectations are in the module and were written before "
        "the first run.",
        "",
        "| Form | Cells | Changed from the CV as it is | to met | from met "
        "| As expected | CVs with a change |",
        "|---|---|---|---|---|---|---|",
    ]
    for form in FORMS:
        mine = [r for r in rows if r["form"] == form]
        moved = changed_cells(rows, form)
        lines.append(
            f"| {form} | {len(mine)} | {len(moved)} | "
            f"{sum(b['status'] == 'met' for _, b in moved)} | "
            f"{sum(a['status'] == 'met' for a, _ in moved)} | "
            f"{sum(r['status'] == r['expected'] for r in mine)} | "
            f"{len({b['id'] for _, b in moved})} |"
        )
    every = [
        pair
        for form in FORMS
        if form not in ("as it is", "again")
        for pair in changed_cells(rows, form)
    ]
    kinds = sorted({r["kind"] for r in rows})
    lines += [
        "",
        "## By kind of requirement, all forms together",
        "",
        "| Kind | Changes | Cells that changed in any form |",
        "|---|---|---|",
    ]
    for kind in kinds:
        mine = [(a, b) for a, b in every if a["kind"] == kind]
        lines.append(
            f"| {kind} | {len(mine)} | "
            f"{len({(a['id'], a['cell']) for a, _ in mine})} |"
        )
    lines += ["", "## Cells that changed", ""]
    lines += [
        f"- {b['id']} cell {b['cell']} ({b['kind']}), {b['form']}: "
        f"{a['status']} to {b['status']} (expected {a['expected']})"
        for a, b in every
    ] or ["- none"]
    if LONG_PATH.exists():
        lines += long_lines(json.loads(LONG_PATH.read_text("utf-8")))
    compared = [
        (name, plain, tidy_rows)
        for name, plain, tidy_rows in (
            ("format", rows, read_rows(tidied(ROWS_PATH))),
            ("long", read_rows(LONG_PATH), read_rows(tidied(LONG_PATH))),
        )
        if plain and tidy_rows
    ]
    if compared:
        lines += tidy_lines(compared)
    lines += [
        "",
        "## Limits",
        "",
        "- Made-up CVs of two shapes; forms that change no word.",
        "- All four runs were made on 2026-11-30 with one code (judgement "
        "version 8). One request of the first try of the last run took over "
        "300 seconds and stopped it; the run made again went through.",
        "- No change with the same text again is not a promise: identical "
        "requests have given two answers elsewhere.",
        "- The long set has no expected statuses: a change says the two "
        "differ, not which is right.",
        "",
    ]
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    """Judge or write the report."""
    cli = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    cli.add_argument("command", choices=("run", "report"))
    cli.add_argument("--set", choices=("format", "long"), default="format")
    cli.add_argument("--tidy", action="store_true")
    args = cli.parse_args(argv)
    if args.command == "run":
        run(requirement_match.judge_each, args.set, args.tidy)
        return 0
    text = report(json.loads(ROWS_PATH.read_text(encoding="utf-8")))
    REPORT_PATH.write_text(text, encoding="utf-8")
    print(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
