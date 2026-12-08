"""The shapes of what the tools answer.

The MCP server publishes these as the output schema of each tool. The
model does not see the "Returns:" part of a docstring (FastMCP keeps only
the summary, the body and the argument descriptions), so the schema is
where it learns which fields an answer has. Keep the names plain.
"""

from typing import TypedDict


class RequirementItem(TypedDict):
    """One requirement of a posting."""

    skill: str
    importance: str
    # Requirements of one group are alternatives: one of them is enough.
    group: str | None
    min_years: int | None
    quote: str


class RequirementsAnswer(TypedDict):
    """The requirements of a posting."""

    posting_id: str
    title: str | None
    requirements: list[RequirementItem]
    excluded_count: int


class CvAnswer(TypedDict):
    """The content of one CV and the years it shows."""

    pseudonym: str
    content: str
    years: str


class JudgementItem(TypedDict):
    """The judgement of one requirement against one CV."""

    skill: str
    importance: str
    # Judgements of one group are of alternatives: one of them is enough.
    group: str | None
    status: str
    quote: str
    note: str


class JudgementsAnswer(TypedDict):
    """The judgements of one candidate against a posting."""

    posting_id: str
    pseudonym: str
    judgements: list[JudgementItem]


class RankItem(TypedDict):
    """One candidate in a ranking."""

    rank: int
    pseudonym: str
    score: float
    met: int
    partial: int
    not_met: int
    unknown: int


class RankingAnswer(TypedDict):
    """The ranking of the pool for a posting."""

    posting_id: str
    ranking: list[RankItem]


class CardCounts(TypedDict):
    """How many requirements of a card have each status.

    A group of alternatives counts once, with its best status.
    """

    met: int
    partial: int
    not_met: int
    unknown: int


class CardAnswer(TypedDict):
    """The card of one candidate for one posting."""

    posting_id: str
    title: str | None
    pseudonym: str
    rank: int
    pool_size: int
    score: float
    # The two parts of the score: how much of the requirements the CV
    # meets, and how much it resembles the posting (BM25, scaled 0 to 1).
    coverage: float
    similarity: float
    counts: CardCounts
    items: list[JudgementItem]
