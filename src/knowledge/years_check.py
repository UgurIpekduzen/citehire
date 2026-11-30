"""A person's answer to a met whose years the program could not settle.

A met of years that holds only by a figure stated apart from the thing
carries a warning (`requirement_match.APART`). Three ways to settle it in
code or by the model were measured and cost right answers (2026-11-30), so a
person does: "met" confirms it, "partial" lowers it. Until then it stays met
and is pending; the approval gate holds an invitation meanwhile.

The answer is laid over the kept judgement when it is read, so the judgement
itself and its stamp do not change, and a new judgement (another CV text,
other requirements, another judge) is pending again.

What this does not do: keep anything (that is the repository), or check
whether the person was right.
"""

from dataclasses import replace

from src.knowledge import requirement_match

CHOICES = ("met", "partial")
# The words added to the note of a judgement a person has answered.
CONFIRMED = "a person confirmed the years"
LOWERED = "a person counted the years as partly met"


def pending(judgement: requirement_match.Judgement) -> bool:
    """Tell whether a judgement still waits for a person."""
    return (
        requirement_match.APART in judgement.note
        and CONFIRMED not in judgement.note
        and LOWERED not in judgement.note
    )


def answered(
    judgement: requirement_match.Judgement, choice: str
) -> requirement_match.Judgement:
    """The judgement as a person's answer leaves it.

    A judgement that waits for no answer is left as it is, so an old answer
    cannot touch a judgement that is no longer warned.

    Args:
        judgement: The judgement as the judge gave it.
        choice: One of `CHOICES`.
    """
    if choice not in CHOICES or not pending(judgement):
        return judgement
    said = CONFIRMED if choice == "met" else LOWERED
    return replace(judgement, status=choice, note=f"{judgement.note}; {said}")


def applied(
    result: requirement_match.CvResult, choices: dict[str, str]
) -> requirement_match.CvResult:
    """The judgements of a CV with a person's answers laid over them.

    Args:
        result: The kept judgements.
        choices: The answer for each requirement that has one, by name.
    """
    if not choices:
        return result
    return replace(
        result,
        judgements=tuple(
            answered(j, choices.get(j.skill, "")) for j in result.judgements
        ),
    )
