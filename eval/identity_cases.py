"""Generated CVs with known identity values, to test identity separation.

Every CV is made from a seed with Faker, so the same seed gives the same
CV. The identity values are fully generated: names from Faker's locales,
e-mail addresses on the reserved domain example.com, phone numbers in
several national formats, and made-up profile links. They are the
canaries: after identity separation none of them may remain in the
content. The same cases serve the leak test.

The sentences of the body are fixed on purpose: they let a test check that
separation takes out identity and nothing else (years, skills and role
words stay).

Run `uv run python -m eval.identity_cases` for the measurement.
"""

import random
import re
import sys
from dataclasses import dataclass

from faker import Faker

from src.identity import detect

SEED = 20261110
LOCALES = ("en_US", "en_GB", "tr_TR", "de_DE")

# Phone formats, as a CV writer might type them: digits are filled in.
PHONE_FORMATS = (
    "+1 (555) {a}-{b}",
    "555-{a}-{b}",
    "+90 5{c} {d} {e} {f}",
    "05{c} {d} {e} {f}",
    "(0212) {d} {e} {f}",
    "+44 20 7946 {a}",
)

BODY = (
    "Led the migration of a payments platform from 2019 to 2023.",
    "Built Python services on PostgreSQL and deployed them on Kubernetes.",
    "Reduced the release time by 40 percent.",
)

# Each template is a CV layout; the placeholders are filled from a case.
TEMPLATES = {
    "classic": ("{name}\n{email} | {phone} | {link}\n\nSUMMARY\n{body}\n"),
    "labeled": (
        "Name: {name}\nEmail: {email}\nPhone: {phone}\nLinkedIn: {link}\n\n"
        "EXPERIENCE\n{body}\n"
    ),
    "caps_title": (
        "{name_upper}\nSenior Data Engineer\n{phone} - {email}\n\n"
        "{body}\n{link}\n"
    ),
    "name_in_body": (
        "{name}\n{email}\n\nPROFILE\n{first} is a backend developer. "
        "{first} {body}\nBest regards,\n{name}\n"
    ),
    "turkish": (
        "Ad Soyad: {name}\nE-posta: {email}\nTelefon: {phone}\n\n"
        "DENEYİM\n{body}\n"
    ),
    "two_phones": (
        "{name}\nContact: {phone}, work {phone2}\n{email} | {link}\n\n{body}\n"
    ),
    # The kinds that are cut and not kept: an address, a birth date, an
    # identity number and the name of a reference.
    "extras": (
        "{name}\n{email} | {phone}\nAdres: {street} Mah. No: {number}\n"
        "Doğum Tarihi: {birth}\nPasaport No: {passport}\n\nEXPERIENCE\n"
        "{body}\nReference: {ref_name}\n"
    ),
}


@dataclass(frozen=True)
class Case:
    """A generated CV and the identity values written into it."""

    template: str
    text: str
    name: str
    first: str
    email: str
    phones: tuple[str, ...]
    link: str
    body: str
    # Values of the kinds that are cut and not kept (empty for a template
    # that has none): the street word, the birth date, a passport number and
    # the reference's name with its words.
    extras: tuple[str, ...] = ()

    def canaries(self) -> list[str]:
        """Every value that must not remain in the content."""
        words = [w for w in re.findall(detect.WORD, self.name) if len(w) >= 2]
        return [
            self.name,
            *words,
            self.email,
            *self.phones,
            self.link,
            *self.extras,
        ]


def fill_phone(rng: random.Random, pattern: str) -> str:
    """Fill a phone format with random digits."""
    digits = {
        "a": f"{rng.randint(1000, 9999)}",
        "b": f"{rng.randint(1000, 9999)}",
        "c": f"{rng.randint(10, 99)}",
        "d": f"{rng.randint(100, 999)}",
        "e": f"{rng.randint(10, 99)}",
        "f": f"{rng.randint(10, 99)}",
    }
    return pattern.format(**digits)


def plausible(name: str) -> bool:
    """Tell whether a generated name looks like a name a CV would carry."""
    if not re.fullmatch(rf"{detect.WORD}( {detect.WORD})*", name):
        return False
    words = name.split()
    # A lower-case particle is a name's own only inside it ("Jan van der
    # Berg"); at the end ("Dussen van") `detect` does not claim to find it.
    return all(
        w[0].isupper()
        or (0 < n < len(words) - 1 and w.lower() in detect.PARTICLES)
        for n, w in enumerate(words)
    )


def handle_for(rng: random.Random, first: str, last: str) -> str:
    """Make the handle of an e-mail address and a profile link.

    Real handles are often not whole words of the name ("mcarter92",
    "hello4821"). If every handle were built from the name, removing the
    name words would also damage the address, and a failing e-mail or
    link detection would stay hidden.
    """
    style = rng.choice(("dotted", "initial", "nick"))
    if style == "dotted":
        return re.sub(r"\W+", "-", f"{first}-{last}".lower()).strip("-")
    if style == "initial":
        joined = re.sub(r"\W+", "", f"{first[0]}{last}".lower())
        return f"{joined}{rng.randint(10, 99)}"
    return f"{rng.choice(('dev', 'pro', 'hello'))}{rng.randint(1000, 9999)}"


def make_case(template: str, seed: int) -> Case:
    """Generate one CV from a template and a seed."""
    rng = random.Random(f"{seed}|{template}")
    fake = Faker(rng.choice(LOCALES))
    fake.seed_instance(rng.randint(0, 2**31))
    first, last = fake.first_name(), fake.last_name()
    # Faker's tr_TR data holds a few names with a stray modifier symbol
    # (for example U+02DC). It also makes a few German surnames with a
    # lower-case word that is not a name particle ("auch"); a header with
    # such a word is outside what the detector claims to find (see
    # detect.PARTICLES). Neither is a name a CV would carry.
    while not plausible(f"{first} {last}"):
        first, last = fake.first_name(), fake.last_name()
    name = f"{first} {last}"
    handle = handle_for(rng, first, last)
    email = f"{handle.replace('-', '.')}@example.com"
    phones = tuple(
        fill_phone(rng, rng.choice(PHONE_FORMATS)) for _ in range(2)
    )
    link = f"linkedin.com/in/{handle}-{rng.randint(10, 99)}"
    body = " ".join(BODY)
    # Drawn after everything above, so the other templates keep their values.
    street = fake.last_name()
    ref_first, ref_last = fake.first_name(), fake.last_name()
    number = rng.randint(2, 99)
    day, month = rng.randint(1, 28), rng.randint(1, 12)
    birth = f"{day:02d}.{month:02d}.{rng.randint(1960, 2002)}"
    passport = f"U{rng.randint(10_000_000, 99_999_999)}"
    text = TEMPLATES[template].format(
        street=street,
        number=number,
        birth=birth,
        passport=passport,
        ref_name=f"{ref_first} {ref_last}",
        name=name,
        name_upper=name.upper(),
        first=first,
        email=email,
        phone=phones[0],
        phone2=phones[1],
        link=link,
        body=body,
    )
    extras: tuple[str, ...] = ()
    if template == "extras":
        extras = (
            street,
            birth,
            passport,
            f"{ref_first} {ref_last}",
            ref_first,
            ref_last,
        )
    return Case(template, text, name, first, email, phones, link, body, extras)


def make_cases(count: int, seed: int = SEED) -> list[Case]:
    """Generate `count` CVs for every template."""
    return [
        make_case(template, seed + i)
        for template in TEMPLATES
        for i in range(count)
    ]


def remaining(content: str, case: Case) -> list[str]:
    """List the canaries of a case that are still in the content.

    Phone numbers are compared by their digits, so a different spacing
    does not hide a leak. A single word counts only as a whole word:
    "van" must not be found inside "advance".
    """
    return leaked_values(content, case.canaries(), case.phones)


def leaked_values(
    text: str, values: list[str], phones: tuple[str, ...] = ()
) -> list[str]:
    """List which of the given identity values appear in a text."""
    left = []
    flat = re.sub(r"\D", "", text)
    lowered = text.lower()
    for value in values:
        if value in phones:
            found = re.sub(r"\D", "", value) in flat
        elif re.fullmatch(detect.WORD, value):
            found = bool(
                re.search(
                    rf"(?<!\w){re.escape(value)}(?!\w)", text, re.IGNORECASE
                )
            )
        else:
            found = value.lower() in lowered
        if found:
            left.append(value)
    return left


def kept(content: str, case: Case) -> bool:
    """Tell whether the fixed body sentences are still in the content."""
    return all(sentence in content for sentence in BODY)


def main() -> int:
    """Measure separation on generated CVs and print one line per template."""
    count = 200
    failed = 0
    for template in TEMPLATES:
        cases = [make_case(template, SEED + i) for i in range(count)]
        leaks = body_lost = 0
        examples: list[str] = []
        for case in cases:
            result = detect.separate(case.text)
            left = remaining(result.content, case)
            leaks += bool(left)
            body_lost += not kept(result.content, case)
            if left and len(examples) < 2:
                examples.append(f"{case.template}: {len(left)} left")
        failed += leaks + body_lost
        print(
            f"{template:13} n={count}  CVs with a leak {leaks:3}  "
            f"body damaged {body_lost:3}  {'; '.join(examples)}"
        )
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
