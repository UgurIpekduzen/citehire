"""Statements of a posting that turn people away by where they come from.

The protected-attribute check of a posting looks at the items the model
extracted. A sentence that excludes people by country or region ("we do not
hire from these countries") is no skill, so the model never makes an item of
it and the check never saw it (found on 2026-12-06 with a real posting).
This module reads the sentences of the posting itself, in code.

The patterns are narrow on purpose. A posting may ask for a time zone, a
work permit or a city ("must live in Ankara"), and those are not flagged: a
sentence is flagged only when it refuses or selects people by their country,
nation or region of origin, or ties the choice of countries to culture. A
flagged sentence is shown to the person and never reaches a score or a
filter, the same as a protected requirement. It is not a legal finding.

What it does not do: judge a sentence that says it by implication, name a
country list it does not know, or read other languages than English and
Turkish.
"""

import re

CATEGORY = "national_origin"

# Words that tell a sentence is about countries or nations of people.
_PLACE = r"(?:countr(?:y|ies)|nations?|nationalit\w+|regions?|continents?)"
_PEOPLE = (
    r"(?:applicants?|candidates?|engineers?|people|persons|developers?"
    r"|professionals?|experts?)"
)

_EN = re.compile(
    # "we do not hire from these countries", "will not employ people from ..."
    rf"\b(?:do(?:es)?\s*not|don'?t|donot|will\s+not|won'?t|cannot|can'?t|never)\s+"
    rf"(?:hire|accept|consider|employ|recruit|take)\w*\s+(?:\w+\s+){{0,4}}from\s+"
    rf"(?:\w+\s+){{0,5}}{_PLACE}\b"
    # "candidates from ... countries will not be considered"
    rf"|\b{_PEOPLE}\s+from\s+(?:\w+\s+){{0,5}}{_PLACE}\s+(?:\w+\s+){{0,3}}"
    r"(?:will|are|may|can|shall)\s+not\b"
    # "no candidates from ... countries"
    rf"|\bno\s+{_PEOPLE}\s+from\b"
    # "we hire from countries within our cultural fit zone", "culture gap
    # with Asian countries": the choice of countries tied to culture.
    rf"|\bcultur\w+\s+(?:fit|gap)s?\b[^.!?\n]{{0,100}}\b{_PLACE}\b"
    rf"|\b{_PLACE}\b[^.!?\n]{{0,100}}\bcultur\w+\s+(?:fit|gap)s?\b",
    re.IGNORECASE,
)

_TR = re.compile(
    # "bu ülkelerden aday alınmaz", "yabancı uyruklu başvurular kabul edilmez"
    r"\b(?:ülke|uyruk|milliyet|kıta|bölge)\w*\s+(?:\w+\s+){0,4}"
    r"(?:alınmaz|alınmayacak|alınmamaktadır|kabul\s+edilmez|kabul\s+edilmeyecek"
    r"|başvuramaz|başvurmasın|istemiyoruz|olmasın)\b"
    r"|\bkültür\w*\s+(?:uyum|fark)\w*\b[^.!?\n]{0,100}\bülke\w*"
    r"|\bülke\w*\b[^.!?\n]{0,100}\bkültür\w*\s+(?:uyum|fark)\w*\b",
    re.IGNORECASE,
)

_SENTENCE = re.compile(r"(?<=[.!?])\s+|\n+")


def flagged_statements(posting: str) -> list[str]:
    """Return the sentences of a posting that turn people away by origin.

    Args:
        posting: The posting text.

    Returns:
        The flagged sentences, in the order of the posting, each once.
    """
    found: list[str] = []
    for sentence in _SENTENCE.split(posting):
        text = sentence.strip()
        if text and (_EN.search(text) or _TR.search(text)):
            if text not in found:
                found.append(text)
    return found


def categories_of(sentence: str) -> tuple[str, ...]:
    """Return the category of origin when the sentence turns people away."""
    if _EN.search(sentence) or _TR.search(sentence):
        return (CATEGORY,)
    return ()
