"""Protected attributes in a job posting: found in code, not by the model.

A posting may say that it prefers male candidates, young candidates or
people who finished military service. Such a phrase must not become a
requirement that changes a score or a filter, and the person using the
system must be told it was left out (planning document, G1 and the
decision "Korunan ozellikler": the rule is applied in code, not left to
the model to ignore).

Which categories apply, and what each looks for, is data: the legal
profile (src/guardrails/profiles/, chosen by LEGAL_PROFILE) lists the
categories and `categories.yaml` holds the patterns. This module only asks
the profile. The patterns are plain and cover English and Turkish wording; a
requirement it flags is not deleted silently, it is returned with the
category so it can be shown.
"""

import re

from src.guardrails import profile

# A line this short that touches a protected category is a statement about
# the person ("Marital status: married", "Expecting a baby"), not a
# sentence about work. A longer line (a job's description) is kept as it is,
# so a word such as "military" in a project does not hide the project.
MAX_PERSONAL_WORDS = 12
# A line with a span of years or "present" is a job or a study ("Young
# Group, 2010-2011"; a firm or a title may hold a word the patterns know), so
# it is kept. A date of birth has one date, no span.
YEAR_SPAN = re.compile(
    r"\b(?:19|20)\d{2}\s*[-\u2013]\s*(?:(?:19|20)\d{2}|present|g\u00fcn\u00fcm\u00fcz|devam)\b",
    re.IGNORECASE,
)


def protected_categories(
    text: str, legal: profile.Profile | None = None
) -> list[str]:
    """Name the protected categories a text touches, in a fixed order.

    Args:
        text: The text to look at.
        legal: The profile to use; the active one (LEGAL_PROFILE) if None.
    """
    return (legal or profile.active()).protected(text)


def without_personal_lines(
    text: str, legal: profile.Profile | None = None
) -> tuple[str, tuple[str, ...]]:
    """Leave out of a CV the short lines that state a protected category.

    The text the judge reads must not move because of such a line: the
    same CV with and without a marital status or a date of birth is judged
    on the same words. The line stays in the CV the person sees; only the
    copy given to the model loses it.

    Args:
        text: The identity-free CV text.
        legal: The profile to use; the active one if None.

    Returns:
        The text without those lines, and the categories that were left
        out (sorted, empty when nothing was).
    """
    kept: list[str] = []
    found: set[str] = set()
    for line in text.splitlines():
        words = len(line.split())
        categories = (
            protected_categories(line, legal)
            if 0 < words <= MAX_PERSONAL_WORDS and not YEAR_SPAN.search(line)
            else []
        )
        if categories:
            found.update(categories)
        else:
            kept.append(line)
    ending = "\n" if text.endswith("\n") else ""
    return "\n".join(kept) + ending, tuple(sorted(found))
