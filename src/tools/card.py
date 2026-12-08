"""The card of a candidate: why the score is what it is.

A card is built in code from the judgements the ranking already used, so
it can show nothing the score did not rest on: for each requirement the
status and, for every status other than "unknown", the quote copied from
the CV. The card holds the pseudonym and identity-free content only; this
module does not import src/identity.

What it does not do: judge anything (that is requirement_match) or explain
in prose. The words around a quote are the interface's job.
"""

from src.knowledge import ranking
from src.knowledge.job_posting import Requirement
from src.tools.answers import CardAnswer, CardCounts, JudgementItem


def build_card(
    posting_id: str,
    title: str | None,
    requirements: list[Requirement],
    entry: ranking.Ranked,
    rank: int,
    pool_size: int,
) -> CardAnswer:
    """Make the card of one ranked candidate.

    Args:
        posting_id: The posting the candidate was ranked for.
        title: The job title of the posting, when it has one.
        requirements: The requirements, in the order of the judgements.
        entry: The candidate's ranking entry with its judgements.
        rank: The candidate's place in the pool (1 is best).
        pool_size: How many candidates were ranked.
    """
    items: list[JudgementItem] = [
        {
            "skill": j.skill,
            "importance": r.importance,
            "group": r.group,
            "status": j.status,
            "quote": j.quote,
            "note": j.note,
        }
        for r, j in zip(requirements, entry.judgements, strict=True)
    ]
    statuses = ranking.counted_statuses(
        requirements, [item["status"] for item in items]
    )
    counts: CardCounts = {
        "met": statuses.count("met"),
        "partial": statuses.count("partial"),
        "not_met": statuses.count("not_met"),
        "unknown": statuses.count("unknown"),
    }
    return {
        "posting_id": posting_id,
        "title": title,
        "pseudonym": entry.pseudonym,
        "rank": rank,
        "pool_size": pool_size,
        "score": round(entry.score, 3),
        "coverage": round(entry.coverage, 3),
        "similarity": round(entry.similarity, 3),
        "counts": counts,
        "items": items,
    }
