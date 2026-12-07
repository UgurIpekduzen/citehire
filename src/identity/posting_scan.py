"""Scan a job posting for identity before it leaves the machine.

`scan.scan` is made for a CV: its name check guesses the candidate's name
from the top of the page, and a posting's top is a title and headings, so
"Preferred Qualifications" stopped a posting while "Contact: Jane Roe"
passed (2026-12-08). A posting's people are the recruiter and the contact,
so this scan keeps every other check of `scan.scan` and looks for a name in
two ways: a given name (the lists of the Faker package, English and Turkish)
followed by a capitalised word, and a capitalised pair after a word that
introduces a person or before a recruiting role.

What it does not do: find a name that is in neither list and has no such
word around it, a single name, an initial, or a name written all in capitals
or all in small letters. The words are a list and stay incomplete. It errs
towards finding one: a company or a product that starts like a given name
stops the posting, which then has to be read by the local model. It is not
used for a CV.
"""

import re

from faker.providers.person.en_US import Provider as English
from faker.providers.person.tr_TR import Provider as Turkish

from src.identity import scan

_GIVEN = frozenset([*English.first_names, *Turkish.first_names])
_CAPITAL = r"[A-ZÇĞİÖŞÜ][a-zçğıöşü]+"
_PAIR = rf"{_CAPITAL}(?:[ \t]+{_CAPITAL}){{1,2}}"
_ANY_PAIR = re.compile(rf"(?<!\w)(?=(({_CAPITAL})[ \t]+{_CAPITAL}))")

# Words after which a capitalised pair is a person. "contact" and "iletişim"
# need a mark or "is": "Contact Center Management" is a field of work.
_BEFORE = re.compile(
    r"(?:(?i:\b(?:contact(?:[ \t]+person)?|iletişim(?:[ \t]+kişisi)?|hr|ik|İK)"
    r"(?:[ \t]*[:–-]|[ \t]+is\b))|"
    r"(?i:\b(?:recruiter|founder|hiring[ \t]+manager|team[ \t]+lead(?:er)?|"
    r"manager[ \t]+will[ \t]+be|posted[ \t]+by|ask[ \t]+for|"
    r"reach[ \t]+out[ \t]+to|"
    r"send[ \t]+(?:your[ \t]+)?(?:cv|resume|application)s?[ \t]+to|"
    r"(?:sorumlu|yetkili|lider|müdür)"
    r"(?:su|si|sü|sı|muz|miz|müz|mız|imiz|ümüz)|"
    r"(?:best|kind)[ \t]+regards|sincerely|saygılarımızla))"
    r"(?:[ \t]+is\b)?[ \t]*[:,–-]?)"
    rf"\s*({_PAIR})"
)
# A pair that a recruiting role follows ("Jane Roe, Talent Partner"), or a
# Turkish sentence that sends the reader to the person.
_BEFORE_ROLE = re.compile(
    rf"({_PAIR})(?:[ \t]*(?:[,–|-]|\n)[ \t]*"
    r"(?i:recruiter|talent[ \t]+(?:partner|acquisition)|hr[ \t]|"
    r"hiring[ \t]+manager|insan[ \t]+kaynakları|ik[ \t]+uzmanı)|"
    r"[ \t]+ile[ \t]+iletişim|['’]n?[ye]?[ea][ \t]+(?:gönder|ilet|ulaş))"
)


def names_a_person(text: str) -> bool:
    """Tell whether a posting seems to name a person."""
    # Bold marks stand between a cue and its name ("**Contact:** ...").
    text = text.replace("*", "")
    if any(found[2] in _GIVEN for found in _ANY_PAIR.finditer(text)):
        return True
    return bool(_BEFORE.search(text) or _BEFORE_ROLE.search(text))


def scan_posting(text: str) -> set[str]:
    """Find the kinds of identity a posting holds.

    Returns:
        The set of kinds, as `scan.scan` names them; empty when nothing was
        found.
    """
    kinds = scan.scan(text) - {scan.KIND_NAME}
    if names_a_person(text):
        kinds.add(scan.KIND_NAME)
    return kinds
