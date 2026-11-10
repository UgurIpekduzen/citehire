"""Scan a text for identity: the check a request passes before it leaves.

`separate` (detect.py) removes identity from a CV; this scan answers a
different question: does this text, as it is about to go somewhere, still
look like it holds identity? It reuses the detectors and adds the values
the caller already knows (for example the canaries of a test run).

The scan reports kinds, never the matched text, so its result can be put
in an audit record. It fails closed in spirit: a heuristic false alarm
blocks a request, a miss is what the leak test and the known values are
there to catch.
"""

import re

from src.identity import detect

KIND_EMAIL = "email"
KIND_PHONE = "phone"
KIND_LINK = "link"
KIND_NAME = "name"
KIND_KNOWN = "known"


def scan(text: str, known_values: tuple[str, ...] = ()) -> set[str]:
    """Find the kinds of identity a text still holds.

    Args:
        text: The text about to be sent.
        known_values: Identity values to look for literally, such as the
            canaries of a test; matched ignoring case, as whole words
            when they are one word.

    Returns:
        The set of kinds found; empty when nothing was found.
    """
    kinds: set[str] = set()
    if detect.EMAIL_PATTERN.search(text):
        kinds.add(KIND_EMAIL)
    if detect.LINK_PATTERN.search(text):
        kinds.add(KIND_LINK)
    if any(
        detect.is_phone(match.group(0))
        for match in detect.PHONE_PATTERN.finditer(text)
    ):
        kinds.add(KIND_PHONE)
    if detect.find_name(text):
        kinds.add(KIND_NAME)
    for value in known_values:
        if not value:
            continue
        if re.fullmatch(detect.WORD, value):
            pattern = rf"(?<!\w){re.escape(value)}(?!\w)"
        else:
            pattern = re.escape(value)
        if re.search(pattern, text, re.IGNORECASE):
            kinds.add(KIND_KNOWN)
    return kinds
