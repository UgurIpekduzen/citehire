"""A street address in a side column: broken over short lines, is it cut.

A side column is read by itself and added after the page's text, with its
lines as narrow as they are drawn (`src/knowledge/ocr.py`). Made-up contact
blocks are wrapped here at the widths of such a column, placed after a CV's
text as the reading places them, and separated by the rules alone. A town or
a district alone is part of the content by design, so only the words of the
street part are judged.

There are two sets of addresses: `seen`, looked at while the rule was
written, and `held`, written beside it and not looked at until the rule was
done. The CV around the block holds lines of work that carry the words of an
address ("Cadde Store", "Daire Başkanlığı"), to see that they stay.

Expectations, written on 2026-11-29 before the first run:

- in each set a word of the street part is left in at most 5 wrappings of
  100 (before the change many more);
- no word of the rest of the CV is removed that is not removed without the
  block, and no date of a job is lost.

The held set was looked at after its first run: 4 of 60 wrappings still
held a street word, and one rule was added for what they showed (a house
number on the line under the street word). Since then the set checks that the
rules keep holding; it no longer says how they do on addresses not seen.

`pages` draws a sidebar with a made-up name, e-mail address, phone, address
and link, has the application read it (needs `task up` and the GPU) and
separates the text. Expectation, written on 2026-11-29 before the pages were
read after the change: no word of a street, no given value, and no name in a
CV the model would see is left. The same trial before the change left words
of a street on 3 of 12 pages.

Run `task eval-identity-column` (no model, a few seconds); `-- pages` reads
the pages first. It writes `eval/results/identity_column.md` (counts and
made-up addresses only).

What this does not do: try the tagger, or cover the forms of address the
rules do not know on one line either.
"""

import argparse
import json
import random
import re
import sys
import textwrap
import time
import unicodedata
from collections import Counter
from collections.abc import Callable
from pathlib import Path

from faker import Faker

from eval import ocr_columns, ocr_repeat, progress
from src.identity import detect, intake
from src.knowledge import ocr

REPORT_PATH = Path(__file__).parent / "results" / "identity_column.md"
PAGES_PATH = Path("data") / "identity-column" / "pages.json"
# The addresses of the page trial: the street and the town.
PAGE_ADDRESSES = (
    ("12 Palmer Street", "Izmir"),
    ("48 Harbour Road", "Bornova, Izmir"),
    ("221 Linden Avenue, Apt. 14", "Ankara"),
    ("7 Cedar Lane", "Kadikoy, Istanbul"),
    ("Atatürk Caddesi No: 112 Daire 5", "Bornova/Izmir"),
    ("Cumhuriyet Mahallesi 1456 Sokak No: 8", "Konak, Izmir"),
    ("Inonu Bulvari No: 27", "Cankaya, Ankara"),
    ("19 Orchard Boulevard", "Eskisehir"),
    ("Gazi Mah. Lale Sok. No: 3 D: 9", "Nilufer, Bursa"),
    ("305 Willow Drive, Suite 22", "Antalya"),
    ("64 Station Street", "35220 Izmir"),
    ("Mimar Sinan Caddesi No: 41", "Alsancak, Izmir"),
)
# What stands in the side column under the contacts.
SIDE_REST = (
    "",
    "SKILLS",
    "SQL",
    "Excel",
    "Reporting",
    "Linux",
    "",
    "EDUCATION",
    "BSc, Lakeside",
    "University",
    "",
    "LANGUAGES",
    "English",
    "Turkish",
)
# Characters to a line of a side column.
WIDTHS = (18, 24, 30)
TOWNS = ("Bornova/Izmir", "Konak, Izmir", "35220 Izmir", "Ankara")
SEEN = (
    "Atatürk Caddesi No: 112 Daire 5",
    "Cumhuriyet Mahallesi 1456 Sokak No: 8",
    "Mimar Sinan Caddesi No: 41",
    "Inonu Bulvari No: 27",
    "Gazi Mah. Lale Sok. No: 3 D: 9",
    "12 Palmer Street",
    "48 Harbour Road",
    "221 Linden Avenue, Apt. 14",
)
HELD = (
    "Şehit Fethi Bey Caddesi No: 55 Kat: 3",
    "Yeni Mahalle Gül Sokak No: 4/2",
    "Ziya Gökalp Bulvarı No: 9 Daire 12",
    "Hürriyet Mah. Barbaros Cad. No: 18",
    "Kazım Dirik Mahallesi 372 Sokak No: 6",
    "Doktor Mustafa Enver Bey Caddesi No: 20",
    "Namık Kemal Mah. 6. Sok. No: 11 D: 2",
    "305 Willow Drive, Suite 22",
    "7 Old Mill Lane",
    "1840 North Maple Court",
)
SETS = {"seen": SEEN, "held": HELD}
# Lines of work that carry words of an address, and short lines beside them.
TRAPS = """\
Cadde Store, Sales Assistant 2016 - 2018
- Ran the Sokak Festival stand
Daire Başkanlığı, Intern 2015 - 2016
Mahalle Market
Kat Planning Team
Reporting
Road safety training
"""
BODY = ocr_repeat.one_person(0, True) + "\n" + TRAPS
# What follows the address in a side column.
AFTER = "\n\nSKILLS\nSQL\nExcel\n\nLANGUAGES\nEnglish\nTurkish"


def words(text: str) -> Counter:
    """The words and figures of a text, case aside."""
    return Counter(re.findall(r"\w+", text.casefold()))


def wrapped(text: str, width: int) -> list[str]:
    """A value as the lines of a column of that many characters."""
    return textwrap.wrap(text, width, break_on_hyphens=False)


def block(street: str, town: str, width: int, heading: bool) -> str:
    """A side column: heading, e-mail, phone, address and what follows."""
    top = ["CONTACT"] if heading else []
    lines = [
        *top,
        "kerem@example.com",
        "+90 500 000 00 00",
        *wrapped(f"{street}, {town}", width),
    ]
    return "\n".join(lines) + AFTER


def judged(street: str, town: str, width: int, heading: bool) -> dict:
    """What one wrapped address leaves, and what else was cut."""
    alone = detect.separate(BODY + AFTER).content
    text = f"{BODY}\n{block(street, town, width, heading)}"
    content = detect.separate(text).content
    own = words(street) + words(town)
    extra = words(content) - words(alone)
    # The numbers of a street also stand elsewhere in a CV, so only what
    # the content holds beyond the CV without the block is counted.
    left = sorted(set(words(street)) & set(extra))
    removed = words(alone) - words(content) - own
    return {
        "street": street,
        "width": width,
        "left": left,
        "removed": sum(removed.values()),
        "dates": sum(
            (
                Counter(detect.DATE_RANGE.findall(alone))
                - Counter(detect.DATE_RANGE.findall(content))
            ).values()
        ),
    }


def run(name: str) -> list[dict]:
    """Every address of a set at every width, with and without a heading."""
    return [
        judged(street, TOWNS[number % len(TOWNS)], width, heading)
        for number, street in enumerate(SETS[name])
        for width in WIDTHS
        for heading in (True, False)
    ]


def person(number: int) -> dict:
    """A made-up person for one page of the trial."""
    fake = Faker("en_US")
    fake.seed_instance(5000 + number)
    figures = random.Random(number)
    first, last = fake.first_name(), fake.last_name()
    street, town = PAGE_ADDRESSES[number]
    return {
        "name": f"{first} {last}",
        "email": f"{first}.{last}@example.com".lower(),
        "phone": f"+90 5{figures.randint(10, 59)} "
        f"{figures.randint(100, 999)} {figures.randint(10, 99)} "
        f"{figures.randint(10, 99)}",
        "street": street,
        "town": town,
        "link": f"linkedin.com/in/{first}-{last}".lower(),
    }


def contacts(who: dict) -> list[str]:
    """The lines of a person's side column, as narrow as it is drawn."""
    lines = []
    for value in (
        who["name"],
        None,
        who["email"],
        who["phone"],
        f"{who['street']}, {who['town']}",
        who["link"],
    ):
        if value is None:
            lines += ["", "CONTACT"]
        else:
            lines += textwrap.wrap(value, ocr_columns.SIDE_WIDTH)
    return lines


def read_pages(reader: Callable[[bytes], str]) -> list[dict]:
    """Draw the sidebar pages and read them as the application does."""
    PAGES_PATH.parent.mkdir(parents=True, exist_ok=True)
    texts = [t for _, _, t in ocr_columns.documents()][: len(PAGE_ADDRESSES)]
    rows = []
    started = time.monotonic()
    for number, text in enumerate(texts):
        who = person(number)
        own = contacts(who)
        image, drawn = ocr_columns.draw_sidebar(text, (*own, *SIDE_REST))[0]
        png = ocr.load_pages(ocr_columns.pdf_of([image]))[0]
        got, _, column = ocr.read_page_image(reader, png)
        got, _ = ocr.checked_page(reader, png, got, column)
        rows.append({"who": who, "own": own, "drawn": drawn, "read": got})
        PAGES_PATH.write_text(json.dumps(rows), encoding="utf-8")
        progress.show("identity column", number + 1, len(texts), started)
    return rows


def plain_words(text: str) -> Counter:
    """The words of a page's text, however its letters are written."""
    parts = re.findall(r"[^\W_]+", unicodedata.normalize("NFKC", text))
    return Counter(p.casefold() for p in parts)


def judged_page(row: dict) -> dict:
    """What one read page leaves in the content, given values or not."""
    who = row["who"]
    others = plain_words(row["drawn"]) - plain_words("\n".join(row["own"]))
    known = detect.Known(who["name"], who["email"], who["phone"])
    given = intake.prepare(row["read"], known)
    guessed = intake.prepare(row["read"])
    kept = plain_words(given.content) - others
    street = [w for w in plain_words(who["street"]) if kept[w]]
    name = plain_words(who["name"])
    return {
        "street": bool(street),
        "given": bool(
            set(name) & set(kept)
            or who["email"] in given.content.lower()
            or who["phone"][-5:] in given.content
        ),
        "status": guessed.status,
        "seen": guessed.status != detect.UNCERTAIN
        and bool(set(name) & set(plain_words(guessed.content) - others)),
    }


def page_lines(rows: list[dict]) -> list[str]:
    """The table of the page trial."""
    got = [judged_page(r) for r in rows]
    held = sum(r["status"] == detect.UNCERTAIN for r in got)
    return [
        "",
        "## Sidebar pages read by the application",
        "",
        "| Pages | A street word left | A given value left | Held back as "
        "uncertain when nothing is given | Name left in a CV the model sees |",
        "|---|---|---|---|---|",
        f"| {len(got)} | {sum(r['street'] for r in got)} | "
        f"{sum(r['given'] for r in got)} | {held} | "
        f"{sum(r['seen'] for r in got)} |",
    ]


def report(rows: dict[str, list[dict]]) -> str:
    """Write the counts by set and width, and what was left."""
    lines = [
        "# Identity separation: an address in a side column",
        "",
        "`eval/identity_column.py`, made-up addresses wrapped at the widths "
        "of a side column, rules alone. The expectations are in the module "
        "and were written before the first run.",
        "",
        "| Set | Width | Wrappings | A street word left | Other words "
        "removed | Dates lost |",
        "|---|---|---|---|---|---|",
    ]
    for name, mine in rows.items():
        for width in WIDTHS:
            got = [r for r in mine if r["width"] == width]
            lines.append(
                f"| {name} | {width} | {len(got)} | "
                f"{sum(bool(r['left']) for r in got)} | "
                f"{sum(r['removed'] for r in got)} | "
                f"{sum(r['dates'] for r in got)} |"
            )
    lines += ["", "## What was left", ""]
    for name, mine in rows.items():
        seen = {
            (r["street"], r["width"], " ".join(r["left"]))
            for r in mine
            if r["left"]
        }
        lines += [
            f"- {name}: {street} at {width}: {left}"
            for street, width, left in sorted(seen)
        ]
    if PAGES_PATH.exists():
        lines += page_lines(json.loads(PAGES_PATH.read_text("utf-8")))
    lines += [
        "",
        "## Limits",
        "",
        "- The held set was looked at after its first run (4 of 60 then); a "
        "street name that runs over two lines above its kind stays.",
        "- Made-up addresses of the Turkish and English forms the rules "
        "know on one line; other forms are not cut on one line either.",
        "- A town or a district alone stays by design.",
        "",
    ]
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    """Read the pages when asked, then run the sets and write the report."""
    cli = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    cli.add_argument("command", nargs="?", choices=("pages",))
    if cli.parse_args(argv).command == "pages":
        read_pages(ocr.recognise_page)
    text = report({name: run(name) for name in SETS})
    REPORT_PATH.write_text(text, encoding="utf-8")
    print(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
