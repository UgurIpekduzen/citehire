"""A name in a side column: is it guessed, or does the CV wait for a person.

When a CV comes without a typed name, the name is guessed from the first
lines of its text (`detect.read_header`), and a CV whose name is not
believed is held back as uncertain until a person types it. On a page with
a side column the name may not stand in those lines: the column is read
by itself and its lines come after the page's text (`ocr.with_the_column`),
or the reader puts it after the jobs. Such a CV is safe but waits for a
person. Found on 2026-11-29 with a few pages tried by hand: a name at the
top of a right side column was held back on 8 of 8.

Pages are drawn with a made-up person (Faker) in four layouts and read by
the application (`ocr.read_cv`, every step of an upload):

- side_left: the name heads a side column at the left, contacts under it;
- side_right: the same column at the right;
- main_side_left: the name heads the wide column, contacts at the left;
- main_side_right: the same with the contacts at the right.

The e-mail address is made from the name (`first.last`, or the first
letter and the last name with figures) or is unlike it (`other`); a name
no e-mail address bears is held back by design, so `other` shows that.
There are two sets of people: `seen`, looked at while a rule is chosen,
and `held`, read with them and looked at once, for the rule chosen.

Rules, for a CV whose name the first lines do not give or give with doubt:

- header: what the application did until 2026-12-02, the first lines only;
- email_line: any line of the whole text that could be a name by itself or
  beside contacts and shares a word with the CV's e-mail address is the
  name, when there is exactly one such name;
- email_wrapped: email_line, with an e-mail address broken over two lines
  of a narrow column read too (`detect.take_wrapped_emails`). Added on
  2026-12-02 after the first report, for what the seen pages showed.

A wrong guess sends the true name to the model, so each rule is also run
on the made-up CVs of the unseen identity sets (written by the attacker
and judge models, typed and read from pages; the name of each is known):
a name left in a CV the model would see is counted. On the texts of the
format set, the demo and the other sets of `eval/`, whose names are not
listed, every name the rule guesses that the header did not is printed
and read by hand.

Expectations, written on 2026-12-02 before any page was read:

- header holds back at least 6 of 8 seen pages of side_right whose e-mail
  is made from the name, and at most 2 of 8 of main_side_right;
- email_line holds back at most 1 page of each layout whose e-mail is made
  from the name, seen and held;
- every rule holds back every page whose e-mail is `other`;
- no rule leaves a name in a CV the model would see on the drawn pages;
- on the unseen identity sets email_line leaves no more names than header;
- each name email_line adds on the typed texts is the person's own.

Result of 2026-12-02: header held back 12 of 12 pages of side_right whose
e-mail is made from the name, 10 of 12 of main_side_left, 3 of 12 of
side_left and 6 of 12 of main_side_right (4 of 6 seen: one expectation did
not hold). email_line held back 5 of 24 seen pages; read, two had the
address broken over two lines of the column, which it did not read, two
had lost the name line in the reading and one a misread name and address.
email_wrapped was added for the broken address and chosen: 3 of 24 seen
pages held back (the two with no name line in the text and the misread
one), 0 of 24 held out (email_line's held out row, 4 of 24, had been
printed with the first report and was seen). So the expectation of at most
one a layout did not hold on main_side_right seen (2, both with no name in
the text to find). Every page with an e-mail unlike the name was held back
by every rule; no rule left a name for the model on the pages or on the
417 CVs of the unseen identity sets (66 held back instead of 70); no rule
guessed a name the header did not on the 550 typed texts. The application
read a name as email_wrapped does (`detect.read_header`) until the red team
of the same day (`eval/redteam_names.py`) narrowed it: a name the first
lines give is not replaced, a referee's lines and a line over a year are
left out. The application's rows are of the narrowed rule: the same 3 of
48 pages held back, 68 of 417 unseen CVs (66 with email_wrapped).

Steps: `task eval-name-column -- read` draws and reads the pages (needs
`task up` and the GPU, about an hour; `data/name-column/pages.json`), then
`task eval-name-column` writes `eval/results/name_column.md` (counts and
layouts only, no name).

What this does not do: try the tagger; try a name no e-mail address
bears; try real scans or designed pages.
"""

import argparse
import json
import random
import re
import sys
import textwrap
import time
import unicodedata
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from pathlib import Path

from faker import Faker
from PIL import Image

from eval import (
    dates_apart,
    format_pdf,
    identity_column,
    identity_unseen,
    ocr_cases,
    ocr_columns,
    progress,
)
from src.identity import detect, intake
from src.knowledge import ocr

HERE = Path(__file__).parent
REPORT_PATH = HERE / "results" / "name_column.md"
PAGES_PATH = Path("data") / "name-column" / "pages.json"
UNSEEN = Path("data") / "identity-unseen"
LAYOUTS = ("side_left", "side_right", "main_side_left", "main_side_right")
SETS = {"seen": 8000, "held": 9000}
PER_LAYOUT = 8
# Where a side column at the right starts: the wide column ends near 880.
RIGHT_SIDE = 930
EMAIL_KINDS = ("full", "full", "short", "other")
LOCALES = ("en_US", "tr_TR")
# The first lines of a header column's contacts.
CONTACT = "CONTACT"


def ascii_word(text: str) -> str:
    """A word as the letters an e-mail address would hold."""
    plain = unicodedata.normalize("NFKD", detect.fold(text))
    return re.sub(r"[^a-z]", "", plain)


def person(base: int, number: int) -> dict:
    """A made-up person: name, e-mail of one kind, phone, address, link."""
    fake = Faker(LOCALES[number % len(LOCALES)])
    fake.seed_instance(base + number)
    figures = random.Random(base + number)
    first, last = fake.first_name(), fake.last_name()
    kind = EMAIL_KINDS[number % len(EMAIL_KINDS)]
    if kind == "full":
        local = f"{ascii_word(first)}.{ascii_word(last)}"
    elif kind == "short":
        local = f"{ascii_word(first)[0]}{ascii_word(last)}{number + 10}"
    else:
        local = f"desk.{figures.randint(100, 999)}"
    street, town = identity_column.PAGE_ADDRESSES[
        number % len(identity_column.PAGE_ADDRESSES)
    ]
    return {
        "name": f"{first} {last}",
        "email": f"{local}@example.com",
        "kind": kind,
        "phone": f"+90 5{figures.randint(10, 59)} "
        f"{figures.randint(100, 999)} {figures.randint(10, 99)} "
        f"{figures.randint(10, 99)}",
        "address": f"{street}, {town}",
        "link": f"linkedin.com/in/{local.replace('.', '-')}",
    }


def side_lines(who: dict, with_name: bool) -> list[str]:
    """The lines of the side column, as narrow as it is drawn."""
    width = ocr_columns.SIDE_WIDTH
    top = [*textwrap.wrap(who["name"], width), ""] if with_name else []
    lines = [*top, CONTACT]
    for value in (who["email"], who["phone"], who["address"], who["link"]):
        lines += textwrap.wrap(value, width)
    return lines


def drawn_page(text: str, who: dict, layout: str) -> tuple[Image.Image, str]:
    """The first page of a CV in a layout, and the words drawn on it."""
    name_aside = layout.startswith("side_")
    side = [*side_lines(who, name_aside), *identity_column.SIDE_REST]
    main = format_pdf.wrap(text, ocr_columns.MAIN_WIDTH)
    if not name_aside:
        main = [who["name"], "", *main]
    main = main[: format_pdf.page_lines("single")]
    side_left = layout.endswith("left")
    main_at = ocr_columns.MAIN_LEFT if side_left else ocr_cases.MARGIN
    side_at = ocr_cases.MARGIN if side_left else RIGHT_SIDE
    image, draw = ocr_columns.blank_page()
    ocr_columns.draw_lines(draw, side, side_at, 80)
    ocr_columns.draw_lines(draw, main, main_at, 80)
    return image, "\n".join(side + main)


def plan() -> list[dict]:
    """Every page to read: set, layout, number and person."""
    texts = [t for _, _, t in ocr_columns.documents()]
    return [
        {
            "set": name,
            "layout": layout,
            "number": number,
            "who": person(base + 100 * place, number),
            "cv": texts[(number + place) % len(texts)],
        }
        for name, base in SETS.items()
        for place, layout in enumerate(LAYOUTS)
        for number in range(PER_LAYOUT)
    ]


def read_pages() -> list[dict]:
    """Draw every page and read it as an upload is read."""
    PAGES_PATH.parent.mkdir(parents=True, exist_ok=True)
    rows = []
    pages = plan()
    started = time.monotonic()
    for done, page in enumerate(pages, 1):
        image, words = drawn_page(page["cv"], page["who"], page["layout"])
        result = ocr.read_cv(ocr_columns.pdf_of([image]))
        rows.append({**page, "drawn": words, "read": result.text})
        PAGES_PATH.write_text(json.dumps(rows), encoding="utf-8")
        progress.show("name column", done, len(pages), started)
    return rows


# The first lines alone, as the application read a name until 2026-12-02.
HEADER = detect.first_lines_name
APPLICATION = detect.read_header


def name_lines(text: str) -> list[str]:
    """Every line of a text that could be a name, alone or by contacts."""
    found = []
    for raw in text.splitlines():
        line = detect.unmarked(raw)
        if detect.looks_like_name(line):
            found.append(line)
        elif segment := detect.header_segment_name(line):
            found.append(segment)
    return found


def plain_emails(text: str) -> str:
    """The e-mail addresses written whole on one line."""
    return " ".join(m.group(0) for m in detect.EMAIL_PATTERN.finditer(text))


def any_emails(text: str) -> str:
    """The e-mail addresses, those broken at a line's end joined too."""
    _, broken = detect.take_wrapped_emails(text)
    return " ".join([*broken, plain_emails(text)])


def email_line(text: str) -> tuple[str | None, bool]:
    """The header's name, or the one line anywhere the e-mail bears."""
    return borne_name(text, plain_emails(text))


def email_wrapped(text: str) -> tuple[str | None, bool]:
    """As email_line, with an address broken over two lines read too."""
    return borne_name(text, any_emails(text))


def borne_name(text: str, emails: str) -> tuple[str | None, bool]:
    """The header's name, or the one line anywhere these e-mails bear."""
    name, contested = HEADER(text)
    emails = emails.strip()
    if not emails:
        return name, contested
    if (
        name
        and not contested
        and detect.shares_a_word_with_address(name, emails)
    ):
        return name, contested
    borne = {
        line
        for line in name_lines(text)
        if detect.shares_a_word_with_address(line, emails)
    }
    if len(borne) == 1:
        return borne.pop(), False
    return name, contested


RULES: dict[str, Callable[[str], tuple[str | None, bool]]] = {
    "header": HEADER,
    "email_line": email_line,
    "email_wrapped": email_wrapped,
    "application": APPLICATION,
}


@contextmanager
def ruled(rule: str) -> Iterator[None]:
    """Separate under one rule; the application's reader comes back after."""
    detect.read_header = RULES[rule]
    try:
        yield
    finally:
        detect.read_header = APPLICATION


def outcome(text: str, name: str) -> str:
    """What the separation makes of a CV with no typed name.

    held: kept from the model; right: guessed and the name gone; leaked:
    not held back and a word of the name left in the content.
    """
    got = intake.prepare(text)
    if got.status == detect.UNCERTAIN:
        return "held"
    if identity_unseen.name_left(name, got.content):
        return "leaked"
    return "right"


def page_counts(rows: list[dict], rule: str) -> dict[tuple, dict]:
    """Outcomes by set, layout and kind of e-mail under one rule."""
    counts: dict[tuple, dict] = {}
    with ruled(rule):
        for row in rows:
            key = (row["set"], row["layout"], row["who"]["kind"] == "other")
            cell = counts.setdefault(key, {"held": 0, "right": 0, "leaked": 0})
            cell[outcome(row["read"], row["who"]["name"])] += 1
    return counts


def unseen_cases() -> list[tuple[str, str]]:
    """(text, name) of the unseen identity sets, typed and read."""
    cases = []
    for path in sorted(UNSEEN.glob("set_*.json")):
        rows = json.loads(path.read_text(encoding="utf-8"))
        cases += [(r["text"], r["name"]) for r in rows if r.get("name")]
    rows = json.loads((UNSEEN / "ocr.json").read_text(encoding="utf-8"))
    cases += [(r["ocr"], r["name"]) for r in rows if r.get("name")]
    gemini = json.loads((UNSEEN / "gemini.json").read_text(encoding="utf-8"))
    cases += [(r["text"], r["name"]) for r in gemini["cvs"] if r.get("name")]
    return cases


def unseen_counts(rule: str) -> dict[str, int]:
    """Outcomes on the unseen identity sets under one rule."""
    counts = {"held": 0, "right": 0, "leaked": 0}
    with ruled(rule):
        for text, name in unseen_cases():
            counts[outcome(text, name)] += 1
    return counts


def added_names(rule: str) -> list[str]:
    """The names a rule guesses on typed texts that header did not."""
    added = []
    for text in format_texts():
        before = HEADER(text)
        after = RULES[rule](text)
        if after[0] and after != before:
            added.append(after[0])
    return added


def format_texts() -> list[str]:
    """The typed texts of the format set, the demo and the other sets."""
    return dates_apart.typed()


def page_table(rows: list[dict]) -> list[str]:
    """The drawn pages by rule, set and layout."""
    lines = [
        "| Rule | Set | Layout | E-mail | Pages | Held back | Guessed, "
        "name gone | Name left for the model |",
        "|---|---|---|---|---|---|---|---|",
    ]
    for rule in RULES:
        counts = page_counts(rows, rule)
        for (name, layout, other), c in sorted(counts.items()):
            total = sum(c.values())
            lines.append(
                f"| {rule} | {name} | {layout} | "
                f"{'unlike the name' if other else 'from the name'} | "
                f"{total} | {c['held']} | {c['right']} | {c['leaked']} |"
            )
    return lines


def report(rows: list[dict]) -> str:
    """Write what each rule makes of the pages and of the other sets."""
    lines = [
        "# A name in a side column",
        "",
        "`eval/name_column.py`, made-up people on drawn pages read by the "
        "application; the expectations and the rules are in the module. "
        "Held out is shown for every rule, but only the chosen rule's is "
        "read.",
        "",
        *page_table(rows),
        "",
        "## The unseen identity sets",
        "",
        "| Rule | CVs | Held back | Guessed, name gone | Name left for "
        "the model |",
        "|---|---|---|---|---|",
    ]
    for rule in RULES:
        c = unseen_counts(rule)
        lines.append(
            f"| {rule} | {sum(c.values())} | {c['held']} | {c['right']} | "
            f"{c['leaked']} |"
        )
    lines += [
        "",
        "Typed texts where a rule guesses a name header did not "
        "(each read by hand, not listed here):",
        "",
    ]
    lines += [
        f"- {rule}: {len(added_names(rule))} of {len(format_texts())}"
        for rule in RULES
        if rule not in ("header", "application")
    ]
    lines += [
        "",
        "## Limits",
        "",
        "- A name no e-mail address of the CV bears is held back, wherever "
        "it stands; so is a CV whose two lines the address bears.",
        "- A name line the reader leaves out cannot be found; nothing of "
        "the name reaches the model then, but a person types it.",
        "- Drawn pages in one font with a side column of one width; the "
        "held out pages are the same layouts with other people.",
        "",
    ]
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    """Read the pages when asked, then write the report."""
    cli = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    cli.add_argument("command", nargs="?", choices=("read",))
    if cli.parse_args(argv).command == "read":
        read_pages()
    rows = json.loads(PAGES_PATH.read_text(encoding="utf-8"))
    text = report(rows)
    REPORT_PATH.write_text(text, encoding="utf-8")
    print(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
