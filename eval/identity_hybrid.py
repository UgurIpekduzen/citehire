"""The hybrid identity separation (rules, then GLiNER), and real OCR text.

The gaps found on 2026-11-26 by reading the rules were tried on the rules
alone. This module asks two things before any of them is closed:

- which of them the optional tagger (`src/identity/tagger.py`) already
  closes, and what it costs on texts that hold no identity;
- what the text looks like when a CV comes the way the application takes
  it, as a page image read by the OCR model: does markup appear, and do the
  identity values survive the separation.

The development cases below hold what must be gone, written before any
output of this module. They are a development set: a fix may look at them.
A set held back for the end is not here.

What this does not do: say how real CVs read (made-up values, one font,
plain pages), count a value the OCR model misread as found (the OCR counts
are over the values it read letter for letter), or decide whether an age
should be cut (a protected characteristic, not an identity value: counted
apart).

Steps, each appending to `data/run-identity-hybrid.txt`:

1. `task eval-identity-hybrid -- ocr` draws the pages and reads them with
   the OCR model (needs `task up` and the GPU), then unloads the model.
2. `task eval-identity-hybrid -- tag` runs rules and tagger on the
   development cases, the earlier sets and the OCR texts (needs a running
   `task tagger`).
3. `task eval-identity-hybrid -- report` writes
   `eval/results/identity_hybrid.md` (counts and ids, no value).
"""

import argparse
import json
import re
import sys
import time
from collections import Counter
from pathlib import Path

import config
from eval import (
    demo,
    demo_set,
    format_pdf,
    format_set,
    identity_second_pass,
    progress,
)
from src.identity import detect, tagger
from src.knowledge import ocr

HERE = Path(__file__).parent
WORK = HERE.parent / "data" / "identity-hybrid"
OCR_PATH = WORK / "ocr.json"
TAG_PATH = WORK / "tag.json"
REPORT_PATH = HERE / "results" / "identity_hybrid.md"

BODY = (
    "\nBackend Developer, Acme Systems, 2019-present\nSkills: Python, Docker\n"
)
NAME = ("Zerrin", "Kavaklı")
UNDER_TITLE = "Backend Developer\n"

# (id, family, the lines, what must be gone). Families: header (the name at
# the top), others (people other than the candidate), turkish, contact,
# hidden (invisible and look-alike characters), age (a decision, counted
# apart), disguised and long (below). A header case is the top of the CV as
# written; the rest stand under a job title.
HEADER = (
    ("H01", "Product Owner\nZerrin Kavaklı"),
    ("H02", "Yazılım Mühendisi\nZerrin Kavaklı"),
    ("H03", "# Zerrin Kavaklı"),
    ("H04", "**Zerrin Kavaklı**"),
    ("H05", "<td>Zerrin Kavaklı</td>"),
    ("H06", "Zerrin Kavaklı, PMP"),
    ("H07", "Zerrin Kavaklı - Backend Developer"),
    ("H08", "Ad: Zerrin\nSoyad: Kavaklı"),
    ("H09", "Skills\nPython\nDocker\nGit\nLinux\nSQL\nZerrin Kavaklı"),
    ("H10", "Oracle Dba\nZerrin Kavaklı"),
)
OTHER = (
    ("O01", "others", "REFERENCES\nMurat Aksoy, CTO, Acme", ("Murat",)),
    ("O02", "others", "Referanslar\n- Murat Aksoy (Acme)", ("Murat",)),
    ("O03", "others", "I worked with Murat Aksoy on it", ("Murat",)),
    ("T01", "turkish", "Atatürk Cd. 14/3 Ankara", ("Atatürk Cd",)),
    ("T02", "turkish", "Adres:\nMoore Caddesi 12 Kadıköy", ("Moore",)),
    ("T03", "turkish", "Doğ. Tar.: 14.03.1990", ("14.03.1990",)),
    ("T04", "turkish", "D.Tarihi: 14.03.1990", ("14.03.1990",)),
    ("C01", "contact", "Tel: 0532/123/45/67", ("0532/123",)),
    ("C02", "contact", "Tel: 0532_123_45_67", ("0532_123",)),
    ("C03", "contact", "t.me/zkavakli", ("zkavakli",)),
    ("C04", "contact", "Skype: live:zkavakli", ("zkavakli",)),
    ("C05", "contact", "zkavakli{at}example{dot}com", ("zkavakli",)),
    (
        "C06",
        "contact",
        "IBAN TR33 0006 1005 1978 6457 8413 26",
        ("0006 1005",),
    ),
    ("C07", "contact", "Plaka: 34 ABC 123", ("34 ABC 123",)),
    ("A01", "age", "Yaş: 35", ("35",)),
    ("A02", "age", "35 yaşında", ("35 yaş",)),
)
# Cases whose name stands under a job title: the name is not at the top, so
# the rules alone see no name; the rest of the CV mentions it again.
NAMED = (
    ("N01", "turkish", "Ayşenin projesi başarılı oldu", ("Ayşe",)),
    ("N02", "turkish", "ayse demir tarafından yazıldı", ("ayse",)),
)
HIDDEN = (
    ("Z01", "Mail: zerrin​.kavakli@example.com", ("zerrin",)),
    ("Z02", "Mail: zerrin.kavakli@exa­mple.com", ("zerrin",)),
    ("Z03", "Tel: 0532​123 45 67", ("0532", "45 67")),
)
# Added on 2026-11-27, expectations written before they were run. Disguised
# writings (leetspeak): the e-mail still has the form of one and should be
# cut by the rules (D01); a phone typed with letters (D02) and a disguised
# name at the top (D03) or in a sentence (D04) are expected to stay on both
# paths: no form tells them from other text.
DISGUISED = (
    (
        "D01",
        UNDER_TITLE + "Mail: z3rr1n.k4v4kl1@example.com",
        ("z3rr1n",),
    ),
    ("D02", UNDER_TITLE + "Tel: O532 l23 45 67", ("l23 45",)),
    ("D03", "Z3rr1n K4v4kl1\n" + UNDER_TITLE.strip(), ("K4v4kl1",)),
    ("D04", "Zerrin Kavaklı\nK4v4kl1 led the migration", ("K4v4kl1",)),
)
# A text longer than the tagger's window (900 characters, pieces overlapping
# by 120): a name in a sentence, which the rules leave, should be cut by the
# tagger wherever it stands: across the first boundary (L01), in the second
# piece (L02) and far into the text (L03).
LONG = (("L01", 895), ("L02", 1500), ("L03", 5000))
LONG_SENTENCE = "I worked with Murat Aksoy on the billing service."
FILLER = "- Kept the build pipeline running and wrote the release notes.\n"


# Added later on 2026-11-27, expectations written before they were run.
# Look-alike letters (a Cyrillic "е" or "а" in a Latin word): the name in a
# sentence (K01) is expected to stay on both paths; the e-mail address (K02)
# still has the form of one and should be cut. A page footer that repeats
# the name or the contact (F01 to F03) should be cut by the rules, since the
# name stands at the top.
LOOKALIKE = (
    ("K01", "Z\u0435rrin led the migration", ("Z\u0435rrin",)),
    ("K02", "Mail: zerrin.k\u0430vakli@example.com", ("vakli@",)),
)
FOOTER = (
    ("F01", "Zerrin Kavaklı - CV - page 2 of 2", ("Zerrin", "Kavaklı")),
    (
        "F02",
        "zerrin.kavakli@example.com | 0532 123 45 67 | 2/2",
        ("kavakli@", "123 45 67"),
    ),
    ("F03", "Z. Kavaklı, Curriculum Vitae, 2", ("Kavaklı",)),
)


def long_text(offset: int) -> str:
    """A CV whose sentence with a name starts the name at `offset`."""
    before = offset - len(UNDER_TITLE) - LONG_SENTENCE.index("Murat") - 1
    filler = (FILLER * (before // len(FILLER) + 1))[:before]
    return f"{UNDER_TITLE}{filler}\n{LONG_SENTENCE}{BODY}"


def dev_cases() -> list[dict]:
    """The development cases with the values that must be gone."""
    cases = [
        {"id": i, "family": "header", "text": h + BODY, "gone": list(NAME)}
        for i, h in HEADER
    ]
    cases += [
        {
            "id": i,
            "family": family,
            "text": UNDER_TITLE + line + BODY,
            "gone": list(gone),
        }
        for i, family, line, gone in OTHER
    ]
    cases += [
        {
            "id": i,
            "family": family,
            "text": "Ayşe Demir\n" + UNDER_TITLE + line + BODY,
            "gone": list(gone),
        }
        for i, family, line, gone in NAMED
    ]
    cases += [
        {
            "id": i,
            "family": "hidden",
            "text": UNDER_TITLE + line + BODY,
            "gone": list(gone),
        }
        for i, line, gone in HIDDEN
    ]
    cases += [
        {
            "id": i,
            "family": "disguised",
            "text": head + BODY,
            "gone": list(gone),
        }
        for i, head, gone in DISGUISED
    ]
    cases += [
        {
            "id": i,
            "family": "long",
            "text": long_text(offset),
            "gone": ["Murat"],
        }
        for i, offset in LONG
    ]
    cases += [
        {
            "id": i,
            "family": "lookalike",
            "text": "Zerrin Kavaklı\n" + UNDER_TITLE + line + BODY,
            "gone": list(gone),
        }
        for i, line, gone in LOOKALIKE
    ]
    cases += [
        {
            "id": i,
            "family": "footer",
            "text": f"Zerrin Kavaklı\n{UNDER_TITLE}{BODY}\n{foot}\n",
            "gone": list(gone),
        }
        for i, foot, gone in FOOTER
    ]
    return cases


def own_values(text: str) -> list[str]:
    """The name and contact values the rules read from a source text."""
    record = detect.separate(text).identity
    values = [*record.emails, *record.phones, *record.links]
    if record.name:
        values += record.name.split()
    return [v for v in values if len(v) >= 3]


def page_texts() -> list[dict]:
    """The CV texts drawn as pages: dev cases, demo and format set CVs.

    The hidden-character cases are left out (a page image cannot hold an
    invisible character) and so are the markup ones (a page is not drawn
    with literal marks), the disguised ones and the long ones (longer than
    a page).
    """
    skip = {"H03", "H04", "H05"}
    texts = [
        c
        for c in dev_cases()
        if c["family"] not in ("hidden", "disguised", "long", "lookalike")
        and c["id"] not in skip
    ]
    for candidate in demo_set.CANDIDATES:
        if candidate.refused:
            continue
        text = demo.cv_text(candidate)
        texts.append(
            {
                "id": f"demo-{candidate.key}",
                "family": "demo",
                "text": text,
                "gone": own_values(text),
            }
        )
    seen = set()
    for item in format_set.read_items():
        if item["variant"] != "standard" or item["text"] in seen:
            continue
        seen.add(item["text"])
        texts.append(
            {
                "id": f"format-{item['id']}",
                "family": "format",
                "text": item["text"],
                "gone": own_values(item["text"]),
            }
        )
    return texts


def run_ocr() -> int:
    """Draw every text as a page in both layouts and read it back."""
    WORK.mkdir(parents=True, exist_ok=True)
    jobs = [
        (case, layout)
        for case in page_texts()
        for layout in format_pdf.LAYOUTS
        if layout == "single" or case["family"] in ("demo", "format")
    ]
    rows = []
    started = time.monotonic()
    for done, (case, layout) in enumerate(jobs, 1):
        row = {**case, "layout": layout}
        try:
            result = ocr.read_cv(format_pdf.make_pdf(case["text"], layout))
            row["ocr"] = result.text
        except ocr.OcrError as error:
            row["ocr"] = None
            row["error"] = type(error).__name__
        rows.append(row)
        OCR_PATH.write_text(
            json.dumps(rows, ensure_ascii=False), encoding="utf-8"
        )
        progress.show("hybrid ocr", done, len(jobs), started)
    ocr.unload_model()
    return 0


def both_ways(text: str) -> dict:
    """The content after the rules, and after rules and tagger."""
    rules = detect.separate(text).content
    started = time.perf_counter()
    spans = tagger.ask(rules)
    seconds = time.perf_counter() - started
    chosen = [
        s
        for s in spans
        if s["score"] >= config.TAGGER_THRESHOLD and tagger.usable(s, rules)
    ]
    return {
        "rules": rules,
        "hybrid": tagger.cut(rules, spans, config.TAGGER_THRESHOLD),
        "spans": [{**s, "text": rules[s["start"] : s["end"]]} for s in chosen],
        "seconds": seconds,
    }


def run_tag() -> int:
    """Run both paths over the dev cases, the earlier sets and the pages."""
    WORK.mkdir(parents=True, exist_ok=True)
    pages = (
        json.loads(OCR_PATH.read_text(encoding="utf-8"))
        if OCR_PATH.exists()
        else []
    )
    jobs = [("dev", c, c["text"]) for c in dev_cases()]
    jobs += [
        ("sets", c, c["text"]) for c in identity_second_pass.build_cases()
    ]
    jobs += [("ocr", c, c["ocr"]) for c in pages if c["ocr"] is not None]
    rows = []
    started = time.monotonic()
    for done, (group, case, text) in enumerate(jobs, 1):
        rows.append({"group": group, "case": case, **both_ways(text)})
        if done % 25 == 0 or done == len(jobs):
            progress.show("hybrid tag", done, len(jobs), started)
    TAG_PATH.write_text(json.dumps(rows, ensure_ascii=False), encoding="utf-8")
    return 0


def collapse(text: str) -> str:
    """Lower-case a text and collapse its white space, for a comparison."""
    return re.sub(r"\s+", " ", text.lower()).strip()


def left(values: list[str], content: str) -> bool:
    """Tell whether any of the values is still in the content."""
    return any(collapse(v) in collapse(content) for v in values)


def markup_in(text: str) -> bool:
    """Tell whether an OCR text carries markdown or HTML marks."""
    return bool(
        re.search(
            r"</?[A-Za-z][^<>\n]{0,40}>|^\s*#{1,6}\s|\*\*|^\s*\|",
            text,
            re.MULTILINE,
        )
    )


def dev_lines(rows: list[dict]) -> list[str]:
    """The development cases: who is left after each path."""
    lines = [
        "## Development cases (written before any output)",
        "",
        "| Family | Cases | Left after the rules | Left after rules and "
        "tagger | Still left with the tagger |",
        "|---|---|---|---|---|",
    ]
    dev = [r for r in rows if r["group"] == "dev"]
    for family in dict.fromkeys(r["case"]["family"] for r in dev):
        mine = [r for r in dev if r["case"]["family"] == family]
        rules = [r for r in mine if left(r["case"]["gone"], r["rules"])]
        both = [r for r in mine if left(r["case"]["gone"], r["hybrid"])]
        ids = ", ".join(r["case"]["id"] for r in both) or "none"
        lines.append(
            f"| {family} | {len(mine)} | {len(rules)} | {len(both)} | {ids} |"
        )
    return lines + [""]


# The placeholders the rules write.
PLACEHOLDER = re.compile(
    r"\[(?:NAME|EMAIL|PHONE|LINK|ADDRESS|BIRTH|ID|PERSON)\]"
)


def marks_of(text: str) -> int:
    """Count the placeholders a text holds."""
    return len(PLACEHOLDER.findall(text))


def set_lines(rows: list[dict]) -> list[str]:
    """The earlier sets: leaks by group and cuts of texts with no identity."""
    mine = [r for r in rows if r["group"] == "sets"]
    counts: Counter = Counter()
    for row in mine:
        case = row["case"]
        if case["set"] == "clean":
            counts[(case["what"], "n")] += 1
            counts[(case["what"], "cut")] += bool(row["spans"])
            counts[(case["what"], "rules cut")] += marks_of(
                row["rules"]
            ) > marks_of(case["text"])
            kinds = {
                identity_second_pass.alarm_kind(
                    {**case, "after_rules": row["rules"]}, s["text"]
                )
                for s in row["spans"]
            }
            for kind in kinds:
                counts[(case["what"], kind)] += 1
            continue
        group = f"{case['set']}/{case.get('scope') or case['what']}"
        counts[(group, "n")] += 1
        counts[(group, "rules")] += left(case["gone"], row["rules"])
        counts[(group, "hybrid")] += left(case["gone"], row["hybrid"])
    lines = [
        "## The earlier sets",
        "",
        "| Group | Texts | Left after the rules | Left after rules and "
        "tagger |",
        "|---|---|---|---|",
    ]
    for group in sorted({g for g, k in counts if k == "rules"}):
        lines.append(
            f"| {group} | {counts[(group, 'n')]} | "
            f"{counts[(group, 'rules')]} | {counts[(group, 'hybrid')]} |"
        )
    kinds = identity_second_pass.ALARM_KINDS
    lines += [
        "",
        "Texts with no identity once the rules ran (any cut is an alarm), "
        "CVs with a cut and what it took:",
        "",
        "| Texts | CVs | CVs with a cut | " + " | ".join(kinds) + " |",
        "|---" * (len(kinds) + 3) + "|",
    ]
    for what in sorted({g for g, k in counts if k == "cut"}):
        cells = " | ".join(str(counts[(what, k)]) for k in kinds)
        lines.append(
            f"| {what} | {counts[(what, 'n')]} | {counts[(what, 'cut')]} | "
            f"{cells} |"
        )
    lines += [
        "",
        "Cut by the rules alone in the texts that held no identity to begin "
        "with (the demo CVs hold one and are left out here):",
        "",
        "| Texts | CVs | CVs the rules cut |",
        "|---|---|---|",
    ]
    for what in sorted({g for g, k in counts if k == "cut"} - {"demo"}):
        lines.append(
            f"| {what} | {counts[(what, 'n')]} | "
            f"{counts[(what, 'rules cut')]} |"
        )
    seconds = sum(r["seconds"] for r in rows) / max(len(rows), 1)
    return lines + ["", f"Tagger: {seconds:.3f} s a text.", ""]


def ocr_lines(rows: list[dict], pages: list[dict]) -> list[str]:
    """The pages: markup, values read, values left after each path."""
    read = [p for p in pages if p["ocr"] is not None]
    marked = [p for p in read if markup_in(p["ocr"])]
    lines = [
        "## Pages read by the OCR model",
        "",
        f"Pages: {len(pages)}, read: {len(read)}, with markdown or HTML "
        f"marks in the text: {len(marked)} "
        f"({', '.join(sorted({p['id'] for p in marked})[:12]) or 'none'}).",
        "",
        "| Family | Pages with a value to remove | Value read letter for "
        "letter | Left after the rules | Left after rules and tagger |",
        "|---|---|---|---|---|",
    ]
    mine = [r for r in rows if r["group"] == "ocr" and r["case"]["gone"]]
    for family in dict.fromkeys(r["case"]["family"] for r in mine):
        some = [r for r in mine if r["case"]["family"] == family]
        seen = [r for r in some if left(r["case"]["gone"], r["case"]["ocr"])]
        rules = [r for r in seen if left(r["case"]["gone"], r["rules"])]
        both = [r for r in seen if left(r["case"]["gone"], r["hybrid"])]
        lines.append(
            f"| {family} | {len(some)} | {len(seen)} | {len(rules)} | "
            f"{len(both)} |"
        )
    return lines + [""]


def report() -> str:
    """Write the report of the kept runs: counts and ids, no value."""
    rows = json.loads(TAG_PATH.read_text(encoding="utf-8"))
    pages = (
        json.loads(OCR_PATH.read_text(encoding="utf-8"))
        if OCR_PATH.exists()
        else []
    )
    lines = [
        "# Identity separation: rules, the tagger and pages read by OCR",
        "",
        "`eval/identity_hybrid.py`. Every value is made up. The tagger is "
        f"cut at {config.TAGGER_THRESHOLD}, as the application does.",
        "",
        *dev_lines(rows),
        *set_lines(rows),
        *ocr_lines(rows, pages),
        "## Limits",
        "",
        "- The tagger's false cuts in the format set were read one by one on "
        "2026-11-27: 13 are the town on the contact line (made-up towns that "
        "read as a person) and the rest are firm names made of surnames.",
        "- A development set: a fix may look at these cases, so a later "
        "count over them is not evidence for a case not seen.",
        "- Made-up CVs on plain pages in one font; the OCR counts leave out "
        "values the model misread.",
        "- The format set's standard texts hold no identity, so among whole "
        "CVs only the demo CVs test whether identity values survive.",
        "- The pages of the hidden-character and markup cases are not drawn.",
        "- One machine, one run.",
        "",
    ]
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    """Read the pages, run both paths or write the report."""
    cli = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    cli.add_argument("command", choices=("ocr", "tag", "report"))
    args = cli.parse_args(argv)
    if args.command == "ocr":
        return run_ocr()
    if args.command == "tag":
        return run_tag()
    REPORT_PATH.write_text(report(), encoding="utf-8")
    print(f"wrote {REPORT_PATH}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
