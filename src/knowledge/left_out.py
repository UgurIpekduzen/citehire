"""Find where a CV states a protected category that the judge never reads.

`protected.without_personal_lines` takes such statements (a marital
status, a date of birth, a religion ...) out of the copy of a CV that the
model judges. The person reading the card sees the whole CV, so a line like
"Marital status: married" stands there with nothing to say that it played
no part. This finds the same stretches in the text the person sees, by the
same rule (`protected.drops_in`), so the card can show them as left out.

It changes no text and reads no model. It is not a part of a judgement:
the judgement goes through `protected.py`, which the judgement stamp
guards; this module only reads it.
"""

from src.guardrails import profile, protected


def spans(
    text: str, legal: profile.Profile | None = None
) -> tuple[list[tuple[int, int]], tuple[str, ...]]:
    """Return the stretches of a CV left out of the judgement.

    Args:
        text: The identity-free CV text, as the card shows it.
        legal: The profile to use; the active one if None.

    Returns:
        The start and end of each stretch, in characters of `text` and in
        order, and the categories they state (sorted, empty when none).
    """
    legal = legal or profile.active()
    found: set[str] = set()
    out: list[tuple[int, int]] = []
    at = 0
    # The lines are those of `without_personal_lines`; keeping the line
    # ends gives each line's place in the text.
    for line in text.splitlines(keepends=True):
        body = line.splitlines()[0] if line.strip("\r\n") else ""
        ranges, categories = protected.drops_in(body, legal)
        out.extend((at + begin, at + end) for begin, end in sorted(ranges))
        found.update(categories)
        at += len(line)
    return out, tuple(sorted(found))
