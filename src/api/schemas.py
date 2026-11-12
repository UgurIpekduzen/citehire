"""Request and response shapes of the API.

None of the responses holds a name or a contact detail: a candidate is a
pseudonym and what the system found in the CV text without identity.
"""

from datetime import datetime
from typing import Literal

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


class WeightsOut(BaseModel):
    """How much a requirement counts in the score, by importance."""

    required: float
    preferred: float
    # The share of the score that comes from the similarity of the CV to
    # the posting; 0 means it is shown but does not count.
    similarity: float = 0.0


class PostingOut(BaseModel):
    """What the system understood of a posting."""

    posting_id: str
    title: str | None
    # The posting as it was uploaded, so the interface can show it again.
    text: str = ""
    requirements: list[RequirementOut]
    excluded: list[ExcludedOut]
    dropped: list[DroppedOut]
    # True once a person confirmed or corrected the requirements.
    approved: bool = False
    weights: WeightsOut = WeightsOut(required=2.0, preferred=1.0)


class RequirementIn(BaseModel):
    """A requirement as a person confirms or corrects it."""

    skill: str = Field(min_length=1, max_length=200)
    importance: Literal["required", "preferred"]
    min_years: int | None = Field(default=None, ge=0, le=60)
    # The words of the posting that state it. A requirement a person adds
    # has none and is its own quote.
    quote: str | None = Field(default=None, max_length=1000)


class RequirementsIn(BaseModel):
    """The list a person confirms; it replaces the extracted requirements."""

    requirements: list[RequirementIn] = Field(min_length=1, max_length=50)


class CvOut(BaseModel):
    """The answer to a CV upload: its pseudonym and nothing of its identity.

    `status` says what happened to the pool: "added" (a new person),
    "unchanged" (the same person with the same CV was already there) or
    "updated" (the same person, a changed CV: the new text replaces it).
    """

    pseudonym: str
    status: Literal["added", "unchanged", "updated"] = "added"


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


class BestSoFar(BaseModel):
    """One of the best candidates among the CVs judged so far."""

    pseudonym: str
    score: float
    met: int
    total: int


class ProgressOut(BaseModel):
    """How far the judging of the pool for a posting has come.

    `best` ranks only the CVs judged so far, so it is provisional: a CV
    not yet judged may still take a place in it.
    """

    posting_id: str
    done: int
    total: int
    best: list[BestSoFar] = []


class PostingSummary(BaseModel):
    """One posting in the list of postings."""

    posting_id: str
    title: str | None
    requirements: int
    approved: bool = False


class CvSummary(BaseModel):
    """One CV in the pool: its pseudonym and how long its content is."""

    pseudonym: str
    characters: int


class CvContentOut(BaseModel):
    """The identity-free content of one CV."""

    pseudonym: str
    content: str


class CardCountsOut(BaseModel):
    """How many requirements of a card have each status."""

    met: int
    partial: int
    not_met: int
    unknown: int


class CardOut(BaseModel):
    """The card of one candidate: score, rank and the quotes behind it."""

    posting_id: str
    title: str | None
    pseudonym: str
    rank: int
    pool_size: int
    score: float
    coverage: float
    similarity: float
    counts: CardCountsOut
    items: list[JudgementOut]


class QuestionIn(BaseModel):
    """A question about one candidate."""

    question: str = Field(min_length=1, max_length=300)


class AnswerOut(BaseModel):
    """The answer to a question: yes, no, unknown or refuse, with a quote."""

    pseudonym: str
    question: str
    answer: str
    evidence: str
    reason: str | None


class AgentRunOut(BaseModel):
    """What an agent run on a ranking task came to."""

    posting_id: str
    order: list[str]
    strict: bool
    tools: list[str]
    steps: int
    seconds: float
    failure: str | None
    intent: str | None
    verdict: str | None


class ApprovalIn(BaseModel):
    """A request to invite one candidate."""

    pseudonym: str = Field(min_length=1, max_length=40)
    reason: str = Field(min_length=1, max_length=100)
    starts_at: datetime
    minutes: int = 45
    location: str = Field(default="", max_length=200)
    language: str = "en"
    requested_by: str = Field(default="interface", max_length=100)


class DecisionIn(BaseModel):
    """A person's decision on a request."""

    approve: bool
    approver: str = Field(min_length=1, max_length=100)
    note: str = Field(default="", max_length=400)


class ApprovalOut(BaseModel):
    """A request for approval and what became of it."""

    id: int
    pseudonym: str
    action: str
    requested_by: str
    reason: str
    status: str
    decided_by: str | None
    note: str | None
    starts_at: str
    minutes: int
    location: str
    language: str
    sent: bool
    # When it was asked, decided and carried out (UTC, ISO 8601).
    requested_at: str
    decided_at: str | None
    completed_at: str | None


class PreviewOut(BaseModel):
    """The invitation as it will read, the name left as a mark."""

    subject: str
    body: str
    attachment: str


class AuditOut(BaseModel):
    """What the audit of the approval records found."""

    requests: int
    carried_out: int
    openings: int
    violations: int
    warnings: int
    # Openings or actions that no approval stands behind.
    unapproved: int


class ComponentOut(BaseModel):
    """One part of the system and what is known of it."""

    id: str
    kind: Literal["core", "optional"]
    status: Literal["ok", "down", "locked"]
    # How long the part took to answer, when it was asked over the network.
    seconds: float | None
    facts: dict[str, str | int | float | bool | None]


class CheckOut(BaseModel):
    """A start-up check: passed, failed, or not known yet (None)."""

    id: str
    ok: bool | None
    detail: str


class ModeOut(BaseModel):
    """The mode the system runs in."""

    data: str
    cloud_paused: bool


class HealthOut(BaseModel):
    """The health of the system."""

    status: Literal["ok", "degraded", "down"]
    checked_at: str
    mode: ModeOut
    components: list[ComponentOut]
    startup: list[CheckOut]
