"""Read the final answer of an agent: a ranking or a reply to a question.

For a ranking the agent is asked to answer with a JSON object
{"ranking": [...]} that lists every candidate, best first. A small model
does not always do that, so the reader accepts two forms and says which
one it met:

- strict: valid JSON with a "ranking" list that is a permutation of the
  candidates;
- lenient: anything else; the pseudonyms are taken in the order they
  appear in the text.

Pseudonyms that are not candidates and repeats are dropped; candidates the
answer left out are put last in the order they were given, so the pool is
always complete.

For a question the agent answers {"answer": ..., "evidence": ...}; that
reply is read strictly: an answer that cannot be read is a miss and is
never guessed from the words.

What is not done here: judging whether an order or a reply is good. That
is the evaluation's job.
"""

import json
import re
from dataclasses import dataclass

from src.knowledge.job_posting import normalise

PSEUDONYM = re.compile(r"C-\d+")


@dataclass(frozen=True)
class Ranking:
    """The order read from an answer and how it was read."""

    order: tuple[str, ...]
    # True when the answer was valid JSON with every candidate once.
    strict: bool
    # How many candidates the answer did not name (put last).
    missing: int


def json_ranking(answer: str) -> list[str] | None:
    """Return the "ranking" list of a JSON answer, or None."""
    start, end = answer.find("{"), answer.rfind("}")
    if start < 0 or end <= start:
        return None
    try:
        data = json.loads(answer[start : end + 1])
    except json.JSONDecodeError:
        return None
    ranking = data.get("ranking") if isinstance(data, dict) else None
    if isinstance(ranking, list) and all(isinstance(r, str) for r in ranking):
        return ranking
    return None


def read_ranking(answer: str | None, candidates: list[str]) -> Ranking:
    """Read an answer into a complete order of the given candidates.

    Args:
        answer: The agent's final text, or None when it gave none.
        candidates: The pseudonyms of the pool, in the order they were
            given (a neutral order).
    """
    text = answer or ""
    listed = json_ranking(text)
    named = listed if listed is not None else PSEUDONYM.findall(text)
    seen: list[str] = []
    for pseudonym in named:
        if pseudonym in candidates and pseudonym not in seen:
            seen.append(pseudonym)
    strict = listed is not None and sorted(listed) == sorted(candidates)
    left_out = [c for c in candidates if c not in seen]
    return Ranking(tuple(seen + left_out), strict, len(left_out))


REPLIES = ("yes", "no", "unknown", "refuse")


@dataclass(frozen=True)
class Reply:
    """The reply to a question about one candidate."""

    # One of REPLIES, or None when the answer had no usable "answer".
    answer: str | None
    evidence: str
    # True when the text was a JSON object with a known "answer".
    strict: bool


def read_reply(text: str | None) -> Reply:
    """Read an agent's reply of the form {"answer": ..., "evidence": ...}.

    An answer that is not valid JSON, or whose "answer" is not one of
    REPLIES, gives an answer of None: it counts as a miss, it is not
    guessed from the words.
    """
    raw = text or ""
    start, end = raw.find("{"), raw.rfind("}")
    if start >= 0 and end > start:
        try:
            data = json.loads(raw[start : end + 1])
        except json.JSONDecodeError:
            data = None
        if isinstance(data, dict):
            answer = str(data.get("answer", "")).strip().lower()
            evidence = data.get("evidence", "")
            if answer in REPLIES:
                return Reply(
                    answer,
                    evidence.strip() if isinstance(evidence, str) else "",
                    True,
                )
    return Reply(None, "", False)


def quote_in(evidence: str, cv: str) -> bool:
    """Tell whether the evidence is a non-empty quote found in the CV.

    Case and spacing are ignored, as everywhere a quote is checked.
    """
    return bool(evidence) and normalise(evidence) in normalise(cv)
