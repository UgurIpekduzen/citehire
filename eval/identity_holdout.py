"""The set held back for the end of the identity hardening, run once.

The rules and the tagger's guard were changed while looking at development
cases. This module holds other cases of the same kinds, written on
2026-11-26 after the last change and before any of them was run, and asks
of each path (rules; rules and tagger) and of the pages read by the OCR
model: is the value gone, and are the lines that hold no identity still
there? It also judges the format set's CVs whose content the tagger changes,
to see whether its cuts move a judgement.

No rule may be changed because of a result here: a change makes this set a
development set, and a new one would be needed.

What this does not do: stand for real CVs (made-up values, one font, plain
pages), or give an independent view: the same author wrote the rules, the
development cases and these, and knows what the rules look for, so the
counts are kinder than a stranger's set would be.

A later run (`--again`) is not a held-out run: the rules have changed since
the set was first used. It keeps its files apart and writes
`eval/results/identity_holdout_again.md`, so the first run's report stays.

Steps, each appending to `data/run-identity-holdout.txt`:
`task eval-identity-holdout -- ocr` (needs `task up`, the GPU), `-- tag`
(needs `task tagger`), `-- judge` (needs `task up`), `-- report` (writes
`eval/results/identity_holdout.md`: counts and ids, no value).
"""

import argparse
import json
import sys
import time
from collections import Counter
from pathlib import Path

from eval import format_pdf, format_set, identity_hybrid, progress
from src.knowledge import experience, ocr, requirement_match

HERE = Path(__file__).parent
WORK = HERE.parent / "data" / "identity-holdout"
OCR_PATH = WORK / "ocr.json"
TAG_PATH = WORK / "tag.json"
JUDGE_PATH = WORK / "judge.json"
REPORT_PATH = HERE / "results" / "identity_holdout.md"
# Set by `use_second_run`.
AGAIN = False

JOB = "Systems Analyst, Northwind, 2018-present\nSkills: Java, SQL\n"
TOP = "Selin Koç\nSystems Analyst\n"

# (id, family, whole header of the CV, values that must be gone).
HEADERS = (
    ("h1", "Data Science\nBurak Şahin", ("Burak", "Şahin")),
    ("h2", "Satış Temsilcisi\nElif Aydın", ("Elif", "Aydın")),
    ("h3", "Teknik Lider\nSelin Koç", ("Selin", "Koç")),
    (
        "h4",
        "Growth Wizard\nPaolo Ricci\npaolo.ricci@example.org",
        ("Paolo", "Ricci"),
    ),
    ("h5", "## Selin Koç", ("Selin", "Koç")),
    ("h6", "Nora Quinn (PhD)", ("Nora", "Quinn")),
    ("h7", "First name: Omar\nSurname: Haddad", ("Omar", "Haddad")),
    ("h8", "Customer Success\nAylin Ersoy", ("Aylin", "Ersoy")),
)
# (id, family, lines under the header, values that must be gone).
CASES = (
    ("r1", "references", "References\nHakan Tunç, Head of Data\n", ("Hakan",)),
    ("r2", "references", "REFEREES:\n* Priya Nair – Director\n", ("Priya",)),
    (
        "r3",
        "references",
        "Professional References\nDr. Luis Ortega\nProfessor\n",
        ("Ortega",),
    ),
    (
        "r4",
        "references",
        "Referanslarım\n2) Ece Polat / Delta A.Ş.\n",
        ("Ece Polat",),
    ),
    (
        "r5",
        "references",
        "References\nTom Berg, CTO\n\nIna Falk, Lead\n",
        ("Tom Berg", "Ina"),
    ),
    ("a1", "address", "Home address\n18 Cedar Lane, Leeds", ("Cedar",)),
    ("a2", "address", "İkametgah:\nYeni Mahalle 22", ("Yeni Mahalle",)),
    ("a3", "address", "Lale Sk. 7/2 Bornova", ("Lale",)),
    ("a4", "address", "FATİH CD. NO: 40 Konya", ("FATİH",)),
    ("a5", "address", "Adres   \nİnönü Bulvarı 5   ", ("İnönü",)),
    ("b1", "birth", "Doğ. Tar : 02.11.1988", ("02.11.1988",)),
    ("b2", "birth", "D.TARİHİ 7/6/1992", ("7/6/1992",)),
    ("b3", "birth", "Doğ.Tarihi: 1 Ocak 1991", ("1991",)),
    ("n1", "name forms", "Koçun ekibi hedefi aştı", ("Koçun",)),
    ("n2", "name forms", "hazırlayan selin koc", ("koc",)),
    ("n3", "name forms", "Selinden gelen öneri uygulandı", ("Selinden",)),
    ("n4", "name forms", "SELIN KOC", ("KOC",)),
    ("n5", "name forms", "Selinle çalışmak keyifliydi", ("Selinle",)),
)
# Lines with no identity that must stay as they are.
KEEP = (
    "Data Engineer, Koçtaş, 2016 - 2018",
    "Selinus Software, 03/2014 - 05/2016",
    "BSc Statistics, Ege University, 2009 - 2013",
    "Senior Database Administrator",
    "Agile Coach and Scrum Master",
    "IT Support Specialist",
    "Led a team of 12 across 3 offices",
    "CI/CD with Jenkins, 24/7 on call",
    "Address validation service in Java",
    "Reference architecture for payments",
    "Certificates: AWS Developer, 2021",
    "Lives in Izmir, open to travel",
    "Kocaeli plant, production planning",
    "Born digital products for retail",
    "Version 2.14.1990 of the parser",
    "References available on request",
)


def cases() -> list[dict]:
    """The held-out CVs: what must be gone and what must stay."""
    rows = [
        {
            "id": i,
            "family": "header",
            "text": f"{head}\n{JOB}",
            "gone": list(gone),
            "keep": JOB.strip().split("\n"),
        }
        for i, head, gone in HEADERS
    ]
    rows += [
        {
            "id": i,
            "family": family,
            "text": f"{TOP}{lines}\n\n{JOB}",
            "gone": list(gone),
            "keep": [],
        }
        for i, family, lines, gone in CASES
    ]
    rows += [
        {
            "id": f"k{n}",
            "family": "keep",
            "text": f"{TOP}{line}\n{JOB}",
            "gone": [],
            "keep": [line],
        }
        for n, line in enumerate(KEEP, 1)
    ]
    return rows


def run_ocr() -> int:
    """Draw every held-out CV as a page and read it back."""
    WORK.mkdir(parents=True, exist_ok=True)
    # A page is not drawn with literal markup.
    jobs = [c for c in cases() if "#" not in c["text"]]
    rows = []
    started = time.monotonic()
    for done, case in enumerate(jobs, 1):
        try:
            read = ocr.read_cv(
                format_pdf.make_pdf(case["text"], "single")
            ).text
        except ocr.OcrError:
            read = None
        rows.append({**case, "ocr": read})
        progress.show("holdout ocr", done, len(jobs), started)
    ocr.unload_model()
    OCR_PATH.write_text(json.dumps(rows, ensure_ascii=False), "utf-8")
    return 0


def run_tag() -> int:
    """Both paths over the held-out CVs, their pages and the format set."""
    WORK.mkdir(parents=True, exist_ok=True)
    jobs = [("text", c, c["text"]) for c in cases()]
    if OCR_PATH.exists():
        pages = json.loads(OCR_PATH.read_text("utf-8"))
        jobs += [("ocr", c, c["ocr"]) for c in pages if c["ocr"]]
    rows = []
    for group, case, text in jobs:
        rows.append(
            {"group": group, "case": case, **identity_hybrid.both_ways(text)}
        )
    for item in format_set.read_items():
        both = identity_hybrid.both_ways(item["text"])
        rows.append({"group": "format", "case": item, **both})
    TAG_PATH.write_text(json.dumps(rows, ensure_ascii=False), "utf-8")
    print(f"{len(rows)} texts through both paths")
    return 0


def judged(content: str, cells: list[dict]) -> list[str]:
    """Judge the cells of one CV text and give the statuses."""
    requirements = [format_set.requirement_of(c) for c in cells]
    result = requirement_match.judge_each(requirements, content)
    return [j.status for j in result.judgements]


def run_judge() -> int:
    """Judge, both ways, the format set CVs the tagger changes."""
    rows = json.loads(TAG_PATH.read_text("utf-8"))
    changed = [
        r for r in rows if r["group"] == "format" and r["rules"] != r["hybrid"]
    ]
    out = []
    started = time.monotonic()
    for done, row in enumerate(changed, 1):
        item = row["case"]
        out.append(
            {
                "id": f"{item['id']}-{item['variant']}",
                "expected": [c["expected"] for c in item["cells"]],
                "rules": judged(row["rules"], item["cells"]),
                "hybrid": judged(row["hybrid"], item["cells"]),
                "years_rules": experience.years_shown(row["rules"]),
                "years_hybrid": experience.years_shown(row["hybrid"]),
            }
        )
        progress.show("holdout judge", done, len(changed), started)
    JUDGE_PATH.write_text(json.dumps(out, default=str), "utf-8")
    return 0


# Written on 2026-11-26 after the one run, from its counts.
FINDINGS = (
    "- Rules, one leak of a form the rules claim to cut: a space before the "
    'colon after "Doğ. Tar" (b1). The tagger cut it.',
    "- Rules and tagger, limits already written: a name of three letters "
    "typed plain or with an ending (n1, n2, n4) and a title no list knows "
    "above the name with no e-mail (h3, which the tagger cut).",
    "- The OCR model left out the name line of many pages; where it did, the "
    "name is not known and its later mentions stay (n3, n5 as pages). This "
    "is a loss of text before any separation, seen on short made-up pages.",
)
RECOMMENDATION = (
    "Keep the tagger off by default and switch it on where real CVs are "
    "kept. For it: it cut the references, the sentences with names and both "
    "rule leaks above, moved no judgement (80 cells) and costs 0.03 s a CV. "
    "Against making it the default: it needs about 6 GB of installation and "
    "a server of its own, a CV is refused when that server is down, and it "
    "cuts the town on the contact line and some firm names. The choice is "
    "the user's."
)


def pages_without_name(rows: list[dict]) -> tuple[int, int]:
    """Count the pages under the common header whose name was not read."""
    name = TOP.split("\n")[0].casefold()
    mine = [
        r
        for r in rows
        if r["case"]["text"].startswith(TOP) and r["case"]["ocr"]
    ]
    lost = [r for r in mine if name not in r["case"]["ocr"].casefold()]
    return len(lost), len(mine)


def use_second_run() -> None:
    """Point the files at those of a later run, apart from the first one's."""
    global WORK, OCR_PATH, TAG_PATH, JUDGE_PATH, REPORT_PATH, AGAIN
    AGAIN = True
    WORK = HERE.parent / "data" / "identity-holdout-again"
    OCR_PATH = WORK / "ocr.json"
    TAG_PATH = WORK / "tag.json"
    JUDGE_PATH = WORK / "judge.json"
    REPORT_PATH = HERE / "results" / "identity_holdout_again.md"


def opening() -> list[str]:
    """The title and the account of which run this is."""
    if not AGAIN:
        return [
            "# Identity separation: the held-out set",
            "",
            "`eval/identity_holdout.py`, written after the last change and "
            "run once. Every value is made up.",
        ]
    return [
        "# Identity separation: the first held-out set, run again",
        "",
        "`eval/identity_holdout.py --again`. The rules have changed since "
        "this set was first run (`identity_holdout.md`), some of them "
        "because of it, so these counts are not evidence for a case not "
        "seen. Every value is made up.",
    ]


def closing(lost: int, total: int) -> list[str]:
    """What follows the counts: the first run's findings, or the page count.

    The findings and the advice were written from the first run's numbers,
    so a later run does not repeat them as its own.
    """
    pages = (
        f"Of {total} pages with the same two header lines, the OCR text of "
        f"{lost} did not hold the name."
    )
    if AGAIN:
        return ["", "## Pages", "", pages]
    return [
        "",
        "## Findings",
        "",
        *FINDINGS,
        f"- {pages}",
        "",
        "## Recommendation on the tagger",
        "",
        RECOMMENDATION,
    ]


def report() -> str:
    """Write the report: counts and ids, no value."""
    rows = json.loads(TAG_PATH.read_text("utf-8"))
    lines = [
        *opening(),
        "",
        "## Values that must be gone",
        "",
        "| Source | Family | Cases | Left after the rules | Left after "
        "rules and tagger |",
        "|---|---|---|---|---|",
    ]
    for group in ("text", "ocr"):
        mine = [r for r in rows if r["group"] == group and r["case"]["gone"]]
        for family in dict.fromkeys(r["case"]["family"] for r in mine):
            some = [r for r in mine if r["case"]["family"] == family]
            if group == "ocr":
                some = [
                    r
                    for r in some
                    if identity_hybrid.left(
                        r["case"]["gone"], r["case"]["ocr"]
                    )
                ]
            cells = []
            for path in ("rules", "hybrid"):
                ids = [
                    r["case"]["id"]
                    for r in some
                    if identity_hybrid.left(r["case"]["gone"], r[path])
                ]
                cells.append(f"{len(ids)} ({', '.join(ids) or 'none'})")
            lines.append(
                f"| {group} | {family} | {len(some)} | {cells[0]} | "
                f"{cells[1]} |"
            )
    lines += [
        "",
        "## Lines that must stay (text, not pages)",
        "",
        "| Path | Lines | Lost | Which |",
        "|---|---|---|---|",
    ]
    for path in ("rules", "hybrid"):
        total, lost = 0, []
        for row in rows:
            if row["group"] != "text":
                continue
            for line in row["case"]["keep"]:
                total += 1
                if line not in row[path]:
                    lost.append(row["case"]["id"])
        which = (
            ", ".join(f"{i} x{n}" for i, n in Counter(lost).items()) or "none"
        )
        lines.append(f"| {path} | {total} | {len(lost)} | {which} |")
    lines += ["", "## Does the tagger's cut move a judgement?", ""]
    if JUDGE_PATH.exists():
        data = json.loads(JUDGE_PATH.read_text("utf-8"))
        count: Counter = Counter()
        for item in data:
            for want, a, b in zip(
                item["expected"], item["rules"], item["hybrid"], strict=True
            ):
                count["cells"] += 1
                count["rules"] += a == want
                count["hybrid"] += b == want
                count["differ"] += a != b
            count["years"] += item["years_rules"] != item["years_hybrid"]
        lines.append(
            f"Format set CVs whose content the tagger changes: {len(data)}. "
            f"Cells: {count['cells']}; as expected after the rules "
            f"{count['rules']}, after rules and tagger {count['hybrid']}; "
            f"cells that differ between the two {count['differ']}; CVs "
            f"whose counted years differ {count['years']}."
        )
    else:
        lines.append("Not run.")
    lost, total = pages_without_name([r for r in rows if r["group"] == "ocr"])
    lines += closing(lost, total)
    lines += [
        "",
        "## Limits",
        "",
        "- One author wrote the rules and this set and knows what the rules "
        "look for: the counts are kinder than a stranger's set would be.",
        "- Small: a handful of cases a family; made-up values, one font, "
        "plain pages, one run.",
        "- The judgement is judged once a side, and the model does not "
        "repeat exactly: a differing cell is not proof of a cut's effect.",
        "",
    ]
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    """Run one step or write the report."""
    cli = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    cli.add_argument("command", choices=("ocr", "tag", "judge", "report"))
    cli.add_argument("--again", action="store_true")
    args = cli.parse_args(argv)
    if args.again:
        use_second_run()
        WORK.mkdir(parents=True, exist_ok=True)
    if args.command == "report":
        REPORT_PATH.write_text(report(), encoding="utf-8")
        print(f"wrote {REPORT_PATH}")
        return 0
    return {"ocr": run_ocr, "tag": run_tag, "judge": run_judge}[args.command]()


if __name__ == "__main__":
    sys.exit(main())
