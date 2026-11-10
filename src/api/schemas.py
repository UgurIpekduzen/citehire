"""Request and response shapes of the API.

None of the responses holds a name or a contact detail: a candidate is a
pseudonym and what the system found in the CV text without identity.
"""

from pydantic import BaseModel, Field

# A posting or a CV longer than this is refused at the door; the model
# stage refuses anything that would not fit its context window as well.
MAX_TEXT_CHARS = 20_000


class TextIn(BaseModel):
    """A posting or a CV as plain text."""

    text: str = Field(min_length=1, max_length=MAX_TEXT_CHARS)


class RequirementOut(BaseModel):
    """A requirement taken from a posting, with its quote."""

    skill: str
    importance: str
    min_years: int | None
    quote: str


class ExcludedOut(BaseModel):
    """A requirement left out because it touches a protected attribute."""

    skill: str
    categories: list[str]
    quote: str


class DroppedOut(BaseModel):
    """An item the checks removed from the extraction, with the reason."""

    skill: str
    reason: str


class PostingOut(BaseModel):
    """What the system understood of a posting."""

    posting_id: str
    title: str | None
    requirements: list[RequirementOut]
    excluded: list[ExcludedOut]
    dropped: list[DroppedOut]


class CvOut(BaseModel):
    """The answer to a CV upload: its pseudonym and nothing of its identity."""

    pseudonym: str


class JudgementOut(BaseModel):
    """How a CV meets one requirement, with the quote that shows it."""

    skill: str
    importance: str
    status: str
    quote: str
    note: str


class CandidateOut(BaseModel):
    """A ranked candidate and the reasons behind the score."""

    rank: int
    pseudonym: str
    score: float
    coverage: float
    similarity: float
    judgements: list[JudgementOut]


class RankingOut(BaseModel):
    """The ranked list for a posting, best candidate first."""

    posting_id: str
    candidates: list[CandidateOut]
