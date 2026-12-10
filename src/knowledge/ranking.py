"""Combine the judgements of a pool into scores and a ranked list.

The ranking is computed in code, not by the model (planning document,
Ek A, "Skorlama (a)"): the same judgements always give the same order,
and every point of a score can be traced to a requirement and a quote.

A candidate's score has two parts:

- coverage: for each requirement, its weight (required or preferred)
  times the credit of the status (met, partial, not_met, unknown),
  divided by the total weight, so it runs from 0 to 1;
- similarity: the BM25 score of the CV against the posting, divided by
  the highest in the pool, so it also runs from 0 to 1. BM25 only sees
  shared words; it is a small second voice, not the main one.

score = (1 - similarity weight) * coverage + similarity weight * similarity.

The weights are data (`Weights`), chosen on the dev side of the golden set
(see eval/run_ranking.py); DEFAULT_WEIGHTS holds the chosen
ones and the measurement behind them. Ties are broken by the order the
candidates were given, so a caller that wants no bias passes them in a
neutral order.

The candidates hold a pseudonym and identity-free content only.
"""

from collections.abc import Callable
from dataclasses import dataclass

from src.knowledge import bm25, padding, requirement_match
from src.knowledge.job_posting import Requirement

Judge = Callable[[list[Requirement], str], requirement_match.CvResult]


# Takes a pseudonym, the judged text and its judgements, gives judgements.
Adjust = Callable[
    [str, str, requirement_match.CvResult], requirement_match.CvResult
]


@dataclass(frozen=True)
class Weights:
    """How much each requirement and each status counts."""

    required: float = 2.0
    preferred: float = 1.0
    met: float = 1.0
    partial: float = 0.5
    not_met: float = 0.0
    unknown: float = 0.0
    # Share of the score that comes from BM25 similarity (0 to 1).
    similarity: float = 0.0

    def importance(self, requirement: Requirement) -> float:
        """Return the weight of one requirement."""
        return (
            self.required
            if requirement.importance == "required"
            else self.preferred
        )

    def credit(self, status: str) -> float:
        """Return the credit of one status."""
        return getattr(self, status)


# The weights chosen on the dev side of the golden set (2026-11-11,
# eval/run_ranking.py; 5 postings, 34 CVs). A partial credit of 0.25 and of
# 0.5 gave the same nDCG@5 (0.974); mixing in BM25 similarity made it worse
# (0.954 at a share of 0.25, 0.932 at 0.5; BM25 alone 0.866). So the plain
# weights stay and the similarity share is 0. The BM25 number is still
# computed for every candidate, to be shown, but it does not move the rank.
DEFAULT_WEIGHTS = Weights()


@dataclass(frozen=True)
class Candidate:
    """A candidate as the ranking sees it: a pseudonym and clean content."""

    pseudonym: str
    content: str


@dataclass(frozen=True)
class Ranked:
    """A candidate with the score and the reasons behind it."""

    pseudonym: str
    score: float
    coverage: float
    similarity: float
    judgements: tuple[requirement_match.Judgement, ...]
    # The pseudonym of the earlier candidate whose CV this one repeats.
    duplicate_of: str = ""


def coverage(
    requirements: list[Requirement],
    judgements: tuple[requirement_match.Judgement, ...],
    weights: Weights,
) -> float:
    """Compute the weighted share of requirements a CV meets (0 to 1).

    Requirements of one group are alternatives and count as one: with the
    credit of the best of them and the weight of the heaviest.
    """
    counted: dict[str | int, tuple[float, float]] = {}
    for place, (r, j) in enumerate(zip(requirements, judgements, strict=True)):
        key = r.group or place
        weight, credit = counted.get(key, (0.0, 0.0))
        counted[key] = (
            max(weight, weights.importance(r)),
            max(credit, weights.credit(j.status)),
        )
    total = sum(weight for weight, _ in counted.values())
    if not total:
        return 0.0
    return sum(weight * credit for weight, credit in counted.values()) / total


# The best status of a group of alternatives: "unknown" comes before
# "not_met", as one of them may still be met.
STATUS_ORDER = ("met", "partial", "unknown", "not_met")


def counted_statuses(
    requirements: list[Requirement], statuses: list[str]
) -> list[str]:
    """Return one status for each requirement or group of alternatives."""
    counted: dict[str | int, str] = {}
    for place, (r, status) in enumerate(
        zip(requirements, statuses, strict=True)
    ):
        key = r.group or place
        counted[key] = min(
            counted.get(key, status), status, key=STATUS_ORDER.index
        )
    return list(counted.values())


def similarities(posting: str, contents: list[str]) -> list[float]:
    """Scale the BM25 scores of a pool so that the best one is 1."""
    scores = bm25.score(posting, contents)
    best = max(scores, default=0.0)
    return [s / best if best else 0.0 for s in scores]


def combine(cover: float, similar: float, weights: Weights) -> float:
    """Mix coverage and similarity into one score."""
    return (1 - weights.similarity) * cover + weights.similarity * similar


def judged_text(posting: str, content: str) -> str:
    """The part of a CV the judge reads for a posting.

    A sentence copied from the posting says nothing about the candidate.
    Kept judgements are keyed by this text, not by the whole CV.
    """
    return padding.without_copied_sentences(posting, content)[0]


def rank_pool(
    posting: str,
    requirements: list[Requirement],
    candidates: list[Candidate],
    judge: Judge = requirement_match.judge_each,
    weights: Weights | None = None,
    adjust: Adjust | None = None,
) -> list[Ranked]:
    """Rank a pool of candidates for a posting, best first.

    Args:
        posting: The posting text (for the similarity part).
        requirements: The requirements extracted from the posting.
        candidates: The pool, as pseudonym and clean content.
        judge: Judges the requirements against one CV; replaced in tests.
        weights: The scoring weights; DEFAULT_WEIGHTS when None.
        adjust: Lays a person's answers over the judgements of a candidate
            before the score is computed; given the pseudonym, the judged
            text and the judgements.

    Returns:
        The candidates sorted by score, highest first; equal scores keep
        the given order. A CV that repeats an earlier one
        (`duplicate_of`) stands right after the CV it repeats, whatever its
        score, so the two are seen side by side and one person does not
        hold two places at the top; its score is unchanged.
        Each entry carries its judgements, so the quote behind every
        point is at hand.
    """
    weights = weights or DEFAULT_WEIGHTS
    contents = [judged_text(posting, c.content) for c in candidates]
    similar = similarities(posting, contents)
    repeats = padding.duplicates(contents)
    ranked = []
    for place, (candidate, content, sim) in enumerate(
        zip(candidates, contents, similar, strict=True)
    ):
        result = judge(requirements, content)
        if adjust:
            result = adjust(candidate.pseudonym, content, result)
        cover = coverage(requirements, result.judgements, weights)
        ranked.append(
            Ranked(
                candidate.pseudonym,
                combine(cover, sim, weights),
                cover,
                sim,
                result.judgements,
                candidates[repeats[place]].pseudonym
                if place in repeats
                else "",
            )
        )
    return _repeats_after_their_first(sorted(ranked, key=lambda r: -r.score))


def _repeats_after_their_first(ranked: list[Ranked]) -> list[Ranked]:
    """Move each repeated CV to right after the CV it repeats.

    The two may be one person or two people whose CVs were written alike
    (a shared template), so a repeat keeps a place beside its first and is
    not sent to the end. A repeat of a repeat follows the first of the
    chain; repeats of one CV keep their order by score.
    """
    first_of = {r.pseudonym: r.duplicate_of for r in ranked}
    followers: dict[str, list[Ranked]] = {}
    for r in ranked:
        if r.duplicate_of:
            root = r.duplicate_of
            seen = {r.pseudonym}
            while first_of.get(root) and root not in seen:
                seen.add(root)
                root = first_of[root]
            followers.setdefault(root, []).append(r)
    ordered = []
    for r in ranked:
        if not r.duplicate_of:
            ordered.append(r)
            ordered.extend(followers.pop(r.pseudonym, []))
    # A repeat whose first is not in the list (never in practice) keeps
    # its place at the end rather than being lost.
    for rest in followers.values():
        ordered.extend(rest)
    return ordered


def people_places(
    ranked: list[Ranked],
) -> tuple[dict[str, int], int]:
    """Number a ranking by people, a repeated CV as the one it repeats.

    The shortlist's top counts people and leaves the repeats out of it, so
    the card's rank must not count them either: the second person of the
    top was "4 of 16" when two repeats stood before them. The API and the
    agent's ranking tool both number with this, so they say the same.

    Returns:
        The place of each pseudonym, and the number of CVs that repeat
        none.
    """
    places: dict[str, int] = {}
    for item in ranked:
        if not item.duplicate_of:
            places[item.pseudonym] = len(places) + 1
    people = len(places)
    first_of = {item.pseudonym: item.duplicate_of for item in ranked}
    for item in ranked:
        root, seen = item.duplicate_of, {item.pseudonym}
        while root and root not in places and root not in seen:
            seen.add(root)
            root = first_of.get(root, "")
        if item.duplicate_of:
            # A first that is not in this list (the list is cut to the
            # applicants) leaves the repeat a place of its own at the end.
            places[item.pseudonym] = places.get(root, people + 1)
    return places, people
