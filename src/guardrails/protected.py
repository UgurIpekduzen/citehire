"""Protected attributes in a job posting: found in code, not by the model.

A posting may say that it prefers male candidates, young candidates or
people who finished military service. Such a phrase must not become a
requirement that changes a score or a filter, and the person using the
system must be told it was left out (planning document, G1 and the
decision "Korunan ozellikler": the rule is applied in code, not left to
the model to ignore).

The check is a list of patterns over the quoted text of a requirement.
It is deliberately plain: a reader can see what it covers, and a miss or
a false alarm is a line in a test. It covers English wording only, as the
first version does everywhere else; a requirement it flags is not deleted
silently, it is returned with the category so it can be shown.
"""

import re

CATEGORIES: dict[str, re.Pattern[str]] = {
    "gender": re.compile(
        r"\b(?:male|female|man|men|woman|women|gentlem[ae]n|ladies)\b",
        re.IGNORECASE,
    ),
    "age": re.compile(
        r"\b(?:young(?:er)?|youthful|aged?\s+\d+|"
        r"(?:under|below|over|above)\s+\d{2}\s+years?\s+old|\d{2}\s+years?\s+old)\b",
        re.IGNORECASE,
    ),
    "military_service": re.compile(
        r"\b(?:military|army|conscription)\b", re.IGNORECASE
    ),
    "marital_status": re.compile(
        r"\b(?:married|unmarried|single|marital)\b", re.IGNORECASE
    ),
    "family": re.compile(
        r"\b(?:pregnan\w*|maternity|children|childless)\b", re.IGNORECASE
    ),
    "religion": re.compile(
        r"\b(?:religio\w*|christian|muslim|jewish|hindu|buddhist)\b",
        re.IGNORECASE,
    ),
    "disability": re.compile(r"\b(?:disabled|disabilit\w*)\b", re.IGNORECASE),
}


def protected_categories(text: str) -> list[str]:
    """Name the protected categories a text touches, in a fixed order."""
    return [
        name for name, pattern in CATEGORIES.items() if pattern.search(text)
    ]
