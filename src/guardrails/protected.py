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
the profile. The patterns are plain and cover English wording only, as the
first version does everywhere else; a requirement it flags is not deleted
silently, it is returned with the category so it can be shown.
"""

from src.guardrails import profile


def protected_categories(
    text: str, legal: profile.Profile | None = None
) -> list[str]:
    """Name the protected categories a text touches, in a fixed order.

    Args:
        text: The text to look at.
        legal: The profile to use; the active one (LEGAL_PROFILE) if None.
    """
    return (legal or profile.active()).protected(text)
