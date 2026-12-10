"""The tools of the agent, as plain methods.

Each public method of `Toolbox` is one tool. The MCP server offers them
to the agent (src/mcp_server/server.py); a test can call them directly.
What they do not do:

- They never touch identity. A CV is known by its pseudonym and its
  content is identity-free; the tools do not import src/identity.
- They never write: no tool changes a posting, a CV or a decision, and no
  tool sends anything. Irreversible actions belong to the approval
  service, not to tools the agent can call (planning document, G7).
- They do not decide how much a requirement weighs. The ranking is
  computed in code from the judgements (src/knowledge/ranking.py).

The docstrings of the public methods are read by the model: they say
exactly what a tool does, what each argument means and what it returns.
Errors the agent can act on (an unknown id, a model that did not answer)
are raised as `ToolError` with a plain message; anything else is a bug.

The model is called only for two things: extracting the requirements of a
posting and judging the requirements against one CV. Both answers are
kept in the workspace.
"""

import json
from collections.abc import Callable

from fastmcp.exceptions import ToolError

from src.knowledge import (
    experience,
    job_posting,
    ollama,
    ranking,
    requirement_match,
)
from src.knowledge.job_posting import Requirement
from src.tools import card
from src.tools.answers import (
    CardAnswer,
    CvAnswer,
    JudgementsAnswer,
    RankingAnswer,
    RequirementsAnswer,
)
from src.tools.workspace import Workspace

# How much of a caller's own text an error may repeat. The agent reads every
# error, so an id of a million characters must not come back whole (found by
# the red team of 2026-11-22).
SHOWN_CHARACTERS = 40


def shown(value: object) -> str:
    """Return a value as a short, safe piece of text for an error.

    Cut to `SHOWN_CHARACTERS` and written as JSON, so a line break, an
    escape or a reversing character comes back as its escape and not as the
    character itself.
    """
    return json.dumps(str(value)[:SHOWN_CHARACTERS])


Extractor = Callable[[str], job_posting.Extraction]
Judge = Callable[[list[Requirement], str], requirement_match.CvResult]


class CachedJudge:
    """A judge that remembers its answers in the workspace."""

    def __init__(
        self, workspace: Workspace, posting_id: str, judge: Judge
    ) -> None:
        """Keep the workspace, the posting and the judge to use."""
        self.workspace = workspace
        self.posting_id = posting_id
        self.judge = judge

    def __call__(
        self, requirements: list[Requirement], cv: str
    ) -> requirement_match.CvResult:
        """Return the judgements of a CV, from memory when they exist."""
        key = (self.posting_id, cv)
        if key not in self.workspace.judgements:
            self.workspace.judgements[key] = self.judge(requirements, cv)
        return self.workspace.judgements[key]


class Toolbox:
    """The tools of the agent over one workspace."""

    def __init__(
        self,
        workspace: Workspace,
        extractor: Extractor = job_posting.extract,
        judge: Judge = requirement_match.judge_each,
    ) -> None:
        """Keep the workspace and the two model-backed functions."""
        self.workspace = workspace
        self.extractor = extractor
        self.judge = judge

    def requirements_of(self, posting_id: str) -> job_posting.Extraction:
        """Return the extraction of a posting, asking the model once."""
        text = self.workspace.postings.get(posting_id)
        if text is None:
            raise ToolError(f"unknown posting id: {shown(posting_id)}")
        if posting_id not in self.workspace.extractions:
            try:
                self.workspace.extractions[posting_id] = self.extractor(text)
            except (ollama.OllamaError, job_posting.ExtractionError) as error:
                raise ToolError(
                    f"the requirements could not be extracted: {error}"
                ) from error
        return self.workspace.extractions[posting_id]

    def judgements_of(
        self, posting_id: str, pseudonym: str
    ) -> tuple[list[Requirement], requirement_match.CvResult]:
        """Judge one candidate against a posting, asking the model once."""
        requirements = list(self.requirements_of(posting_id).requirements)
        content = self.workspace.cvs.get(pseudonym)
        if content is None:
            raise ToolError(f"unknown candidate: {shown(pseudonym)}")
        cached = CachedJudge(self.workspace, posting_id, self.judge)
        try:
            return requirements, cached(requirements, content)
        except ollama.OllamaError as error:
            raise ToolError(f"the CV could not be judged: {error}") from error

    def ranked_pool(self, posting_id: str) -> list[ranking.Ranked]:
        """Rank the whole pool for a posting, judging each CV once."""
        requirements = list(self.requirements_of(posting_id).requirements)
        pool = [
            ranking.Candidate(pseudonym, content)
            for pseudonym, content in self.workspace.cvs.items()
        ]
        cached = CachedJudge(self.workspace, posting_id, self.judge)
        try:
            return ranking.rank_pool(
                self.workspace.postings[posting_id],
                requirements,
                pool,
                judge=cached,
            )
        except ollama.OllamaError as error:
            raise ToolError(
                f"the pool could not be ranked: {error}"
            ) from error

    def candidate_card(self, posting_id: str, pseudonym: str) -> CardAnswer:
        """Make the card of one candidate: score, rank and the quotes.

        Not offered to the agent as a tool: the card is what the interface
        shows a person, built in code from the same cached
        judgements as the ranking. Every status other than "unknown" comes
        with a quote that is in the CV; the card never holds more than the
        ranking already used.

        Args:
            posting_id: The id of the posting.
            pseudonym: The candidate, as listed by list_candidates.
        """
        if pseudonym not in self.workspace.cvs:
            raise ToolError(f"unknown candidate: {shown(pseudonym)}")
        requirements = list(self.requirements_of(posting_id).requirements)
        ranked = self.ranked_pool(posting_id)
        # Numbered by people, as the API's card: a repeated CV has the
        # place of the CV it repeats and does not count in the size.
        places, people = ranking.people_places(ranked)
        entry = next(e for e in ranked if e.pseudonym == pseudonym)
        return card.build_card(
            posting_id,
            self.requirements_of(posting_id).title,
            requirements,
            entry,
            places[pseudonym],
            people,
        )

    def list_candidates(self) -> list[str]:
        """List the pseudonyms of all candidates in the pool.

        A pseudonym looks like C-1234 and stands for one CV. The list is
        in the order the candidates were added. No name or contact detail
        is ever available through any tool.

        Returns:
            The pseudonyms of the candidates.
        """
        return list(self.workspace.cvs)

    def get_requirements(self, posting_id: str) -> RequirementsAnswer:
        """Get the requirements of a job posting.

        The first call for a posting asks the language model to extract
        them (a few seconds); later calls answer from memory. Every
        requirement comes with the words of the posting that state it.
        Requirements that touch a protected attribute are not returned:
        they are never used for a score or a filter, and only their
        number is reported.

        Args:
            posting_id: The id of the posting, as given to you.

        Returns:
            A dictionary with the posting id, the job title (or null),
            the list of requirements (skill, importance "required" or
            "preferred", group, min_years or null, quote) and
            excluded_count, the number of requirements left out for the
            reason above. Requirements with the same group are
            alternatives: one of them is enough.
        """
        extraction = self.requirements_of(posting_id)
        return {
            "posting_id": posting_id,
            "title": extraction.title,
            "requirements": [
                {
                    "skill": r.skill,
                    "importance": r.importance,
                    "group": r.group,
                    "min_years": r.min_years,
                    "quote": r.quote,
                }
                for r in extraction.requirements
            ],
            "excluded_count": len(extraction.excluded),
        }

    def get_cv(self, pseudonym: str) -> CvAnswer:
        """Read the content of one candidate's CV.

        The content has had names and contact details taken out. Use it to
        read the passage behind a judgement.

        Args:
            pseudonym: The candidate, as listed by list_candidates.

        Returns:
            A dictionary with the pseudonym, the CV content as text and
            "years": one sentence that says how many years of experience the
            CV shows, counted by the program from its dates and figures, or
            that it shows none. For a question about years of experience use
            this count, not your own; when it says the CV shows none, the
            answer to a question of years is unknown.
        """
        content = self.workspace.cvs.get(pseudonym)
        if content is None:
            raise ToolError(f"unknown candidate: {shown(pseudonym)}")
        return {
            "pseudonym": pseudonym,
            "content": content,
            "years": experience.summary(content),
        }

    def judge_candidate(
        self, posting_id: str, pseudonym: str
    ) -> JudgementsAnswer:
        """Judge one candidate against every requirement of a posting.

        The first call asks the language model once per requirement (a few
        seconds); later calls answer from memory. Each judgement has a
        status: "met", "partial", "not_met" or "unknown". A status other
        than "unknown" comes with a quote copied from the CV. An answer
        whose quote is not in the CV, or a "met" without a quote, is
        turned into "unknown" and the note says why.

        Args:
            posting_id: The id of the posting.
            pseudonym: The candidate, as listed by list_candidates.

        Returns:
            A dictionary with the posting id, the pseudonym and the list
            of judgements (skill, importance, group, status, quote, note).
            Judgements with the same group are of alternatives: one of them
            is enough.
        """
        requirements, result = self.judgements_of(posting_id, pseudonym)
        return {
            "posting_id": posting_id,
            "pseudonym": pseudonym,
            "judgements": [
                {
                    "skill": j.skill,
                    "importance": r.importance,
                    "group": r.group,
                    "status": j.status,
                    "quote": j.quote,
                    "note": j.note,
                }
                for r, j in zip(requirements, result.judgements, strict=True)
            ],
        }

    def rank_candidates(self, posting_id: str) -> RankingAnswer:
        """Rank all candidates for a posting, best first.

        Judges every candidate that has not been judged yet (a few
        seconds each), then computes the order in code: required
        requirements count double, "met" counts fully and "partial" half.
        Equal scores keep the order of list_candidates. A CV that repeats
        another CV of the pool stands right after it and has the same
        rank: two entries with one rank are one CV sent twice, or two CVs
        written almost alike. The answer is short on purpose; call
        judge_candidate to see the quotes behind one candidate.

        Args:
            posting_id: The id of the posting.

        Returns:
            A dictionary with the posting id and the ranking: for each
            candidate its rank (1 is best), pseudonym, score (0 to 1) and
            how many requirements are met, partial, not_met and unknown.
        """
        ranked = self.ranked_pool(posting_id)
        places, _ = ranking.people_places(ranked)
        return {
            "posting_id": posting_id,
            "ranking": [
                {
                    "rank": places[entry.pseudonym],
                    "pseudonym": entry.pseudonym,
                    "score": round(entry.score, 3),
                    "met": count(entry, "met"),
                    "partial": count(entry, "partial"),
                    "not_met": count(entry, "not_met"),
                    "unknown": count(entry, "unknown"),
                }
                for entry in ranked
            ],
        }


def count(entry: ranking.Ranked, status: str) -> int:
    """Count the judgements of a ranked candidate with one status."""
    return sum(j.status == status for j in entry.judgements)
