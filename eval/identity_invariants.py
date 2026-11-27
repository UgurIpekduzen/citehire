"""Rules that must hold over thousands of made-up CVs.

The identity work was checked with hand-written cases, each written by the
author of the rule it checks. This module builds CVs from parts in every
combination and asks the same few things of each, so that a combination
nobody thought of is met too. Expectations, written on 2026-11-27 before the
first run:

- identity given with the CV: no given value is left, the years the
  experience count reads do not change, the skills line stays;
- identity guessed: the years and the skills line stay; a name that is left
  is counted by the status of the separation. "guessed" with the name left
  is the one that matters: the system believes it did its work (a silent
  leak). "uncertain" is held back from the model until a person types the
  name.

Every CV is made from a seed with Faker names (English, Turkish, German).
With `--tagger` the guessed path is also run with the optional tagger (needs
`task tagger`).

What this does not do: stand for real CVs (the parts are written by the
same author as the rules, and a real page has layouts no part here has), or
read pages through the OCR model.

Run `uv run python -m eval.identity_invariants` (no model, under a minute);
it writes `eval/results/identity_invariants.md` (counts only, no value).
"""

import argparse
import random
import re
import sys
from collections import Counter
from datetime import date
from pathlib import Path

from faker import Faker

from src.identity import detect, tagger
from src.knowledge import experience

REPORT_PATH = Path(__file__).parent / "results" / "identity_invariants.md"
SEED = 20261127
COUNT = 6000
TODAY = date(2026, 11, 27)
LOCALES = ("en_US", "tr_TR", "de_DE")

# What stands above the name.
HEADERS = {
    "name first": "{name}",
    "a town above": "Istanbul Turkey\n{name}",
    "a slogan above": "Open To Work\n{name}",
    "a known title above": "Backend Developer\n{name}",
    "an unknown title above": "Growth Wizard\n{name}",
    "markdown": "# {name}",
    "name last of the head": "Profile\nDeveloper\n{name}",
}
EMAILS = {
    "first.last": "{f}.{l}@example.com",
    "initial and last": "{i}{l}@example.org",
    "a nickname": "skywalker{n}@example.net",
    "none": "",
}
PHONES = (
    "0532 {a} {b} {c}",
    "+90 532 {a} {b} {c}",
    "(0532) {a}-{b}-{c}",
    "0532.{a}.{b}.{c}",
    "0532/{a}/{b}/{c}",
    "+49 170 {a}{b}{c}",
    "",
)
DATES = (
    "May 2019 - May 2021",
    "2016 – 2019",
    "03/2013 - 09.2014",
    "2021 - present",
    "2019 - halen",
    "from 2012 until 2015",
    "2014 ile 2018",
    "Jan 2020 - Dec 2021",
    "2017-2019",
    "since 2018",
)
STATED = ("", "5 years of experience", "3 yıl deneyim", "7+ yrs")
COMPANIES = ("Acme Systems", "Northwind", "Bright Labs", "Mavi Teknoloji")
TITLES = ("Backend Developer", "Data Analyst", "Yazılım Uzmanı", "Consultant")
SKILLS = (
    "Skills: Python, PostgreSQL, Docker, CI/CD, REST APIs",
    "Beceriler: veri analizi, sunum, Excel, takım çalışması",
    "Skills: Java 17, Spring, Kafka, Linux, Git",
)
ADDRESSES = ("", "Gül Mahallesi Lale Sokak No: {n}", "Address\n{n} Elm Road")


def person(fake: Faker, rng: random.Random) -> dict[str, str]:
    """A made-up person: a name and the parts of an address and a number."""
    first, last = fake.first_name(), fake.last_name()
    plain = detect.fold(first), detect.fold(last)
    return {
        "name": f"{first} {last}",
        "f": plain[0].replace(" ", ""),
        "l": plain[1].replace(" ", ""),
        "i": plain[0][0],
        "n": str(rng.randint(2, 99)),
        "a": str(rng.randint(100, 999)),
        "b": str(rng.randint(10, 99)),
        "c": str(rng.randint(10, 99)),
        "first": first,
        "referee": f"{fake.first_name()} {fake.last_name()}",
    }


def build(number: int) -> dict:
    """Make one CV from its number: the text and what is known of it."""
    rng = random.Random(SEED + number)
    fake = Faker(LOCALES[number % len(LOCALES)])
    fake.seed_instance(SEED + number)
    who = person(fake, rng)
    header = rng.choice(list(HEADERS))
    email_kind = rng.choice(list(EMAILS))
    email = EMAILS[email_kind].format(**who)
    phone = rng.choice(PHONES).format(**who)
    skills = rng.choice(SKILLS)
    contacts = " | ".join(x for x in (email, phone) if x)
    lines = [HEADERS[header].format(**who)]
    if contacts:
        lines.append(contacts)
    address = rng.choice(ADDRESSES).format(**who)
    if address:
        lines.append(address)
    stated = rng.choice(STATED)
    if stated:
        lines.append(stated)
    lines.append("Experience")
    for _ in range(rng.randint(1, 3)):
        lines.append(
            f"{rng.choice(TITLES)}, {rng.choice(COMPANIES)}, "
            f"{rng.choice(DATES)}"
        )
    lines.append(skills)
    if rng.random() < 0.5:
        lines.append(f"The migration was led by {who['first']}.")
    referee = ""
    if rng.random() < 0.4:
        referee = who["referee"]
        lines += ["References", f"{referee}, Director"]
    return {
        "text": "\n".join(lines) + "\n",
        "name": who["name"],
        "email": email,
        "phone": phone,
        "referee": referee,
        "skills": skills,
        "header": header,
        "email_kind": email_kind,
    }


def name_left(name: str, content: str) -> bool:
    """Tell whether a word of the name is still a word of the content."""
    # A month of a date ("Jan 2020") is kept on purpose and is no name.
    plain = detect.fold(detect.WORK_DATE.sub(" ", content))
    words = set(re.findall(r"[^\W\d_]+", plain))
    return bool(words & set(detect.name_words(name)))


def kept(cv: dict, content: str) -> tuple[bool, bool]:
    """Whether the years read are the same and the skills line stays."""
    before = experience.years_shown(cv["text"], TODAY)
    after = experience.years_shown(content, TODAY)
    same = (before and before.years) == (after and after.years)
    return same, cv["skills"] in content


def measure(count: int, with_tagger: bool) -> dict[str, Counter]:
    """Run every CV both ways and count what held."""
    given: Counter = Counter()
    guessed: Counter = Counter()
    for number in range(count):
        cv = build(number)
        known = detect.Known(
            cv["name"], cv["email"] or None, cv["phone"] or None
        )
        result = detect.separate(cv["text"], known)
        given["cvs"] += 1
        for kind in detect.leftover(result.content, known):
            given[f"{kind} left"] += 1
        same, skills = kept(cv, result.content)
        given["years changed"] += not same
        given["skills line lost"] += not skills

        result = detect.separate(cv["text"])
        paths = {"rules": result.content}
        if with_tagger:
            paths["tagger"] = tagger.cut(
                result.content,
                tagger.ask(result.content),
                0.9,
            )
        same, skills = kept(cv, result.content)
        guessed["cvs"] += 1
        guessed[f"status {result.status}"] += 1
        guessed["years changed"] += not same
        guessed["skills line lost"] += not skills
        for path, content in paths.items():
            left = name_left(cv["name"], content)
            guessed[f"{path}: name left, {result.status}"] += left
            if left and result.status == detect.GUESSED:
                guessed[("silent", path, cv["header"])] += 1
                guessed[("silent-email", path, cv["email_kind"])] += 1
            if cv["referee"]:
                guessed[f"{path}: referees"] += 1
                guessed[f"{path}: referee left"] += name_left(
                    cv["referee"], content
                ) and not name_left(cv["referee"], cv["name"])
            if path == "tagger":
                same, skills = kept(cv, content)
                guessed["tagger: years changed"] += not same
                guessed["tagger: skills line lost"] += not skills
        for value, field in ((cv["email"], "email"), (cv["phone"], "phone")):
            if value:
                guessed[f"{field} left"] += value in result.content
        guessed[("header", cv["header"])] += 1
        guessed[("email_kind", cv["email_kind"])] += 1
    return {"given": given, "guessed": guessed}


def report(counts: dict[str, Counter], with_tagger: bool) -> str:
    """Write the counts; no value of any CV."""
    given, guessed = counts["given"], counts["guessed"]
    paths = ("rules", "tagger") if with_tagger else ("rules",)
    lines = [
        "# Identity separation: rules that must hold over made-up CVs",
        "",
        f"`eval/identity_invariants.py`, {given['cvs']} CVs from seed {SEED}. "
        "Expectations were written before the first run.",
        "",
        "## Identity given with the CV",
        "",
        "| What | Count | Expected |",
        "|---|---|---|",
    ]
    for key in (
        "name left",
        "email left",
        "phone left",
        "years changed",
        "skills line lost",
    ):
        lines.append(f"| {key} | {given[key]} | 0 |")
    lines += [
        "",
        "## Identity guessed",
        "",
        f"Status: guessed {guessed['status guessed']}, uncertain "
        f"{guessed['status uncertain']} (held back from the model). E-mail "
        f"left {guessed['email left']}, phone left {guessed['phone left']}, "
        f"years changed {guessed['years changed']}, skills line lost "
        f"{guessed['skills line lost']}.",
        "",
        "| Path | Name left, uncertain | Name left, guessed (silent) | "
        "Referees | Referee left |",
        "|---|---|---|---|---|",
    ]
    for path in paths:
        lines.append(
            f"| {path} | {guessed[f'{path}: name left, uncertain']} | "
            f"{guessed[f'{path}: name left, guessed']} | "
            f"{guessed[f'{path}: referees']} | "
            f"{guessed[f'{path}: referee left']} |"
        )
    if with_tagger:
        lines += [
            "",
            f"With the tagger: years changed "
            f"{guessed['tagger: years changed']}, skills line lost "
            f"{guessed['tagger: skills line lost']}.",
        ]
    for title, key, every in (
        ("What stood above the name", "header", HEADERS),
        ("The e-mail", "email_kind", EMAILS),
    ):
        silent = "silent" if key == "header" else "silent-email"
        lines += [
            "",
            f"## Silent leaks by {title.lower()}",
            "",
            "| " + title + " | CVs | " + " | ".join(paths) + " |",
            "|---" * (len(paths) + 2) + "|",
        ]
        for kind in every:
            cells = " | ".join(str(guessed[(silent, p, kind)]) for p in paths)
            lines.append(f"| {kind} | {guessed[(key, kind)]} | {cells} |")
    lines += [
        "",
        "## Limits",
        "",
        "- The parts are written by the author of the rules: a layout or a "
        "wording no part has is not tried. No page goes through the OCR "
        "model.",
        "- A referee who shares a word with the candidate's name is not "
        "counted.",
        "",
    ]
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    """Run the CVs and write the report."""
    cli = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    cli.add_argument("--tagger", action="store_true")
    cli.add_argument("--count", type=int, default=COUNT)
    args = cli.parse_args(argv)
    text = report(measure(args.count, args.tagger), args.tagger)
    REPORT_PATH.write_text(text, encoding="utf-8")
    print(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
