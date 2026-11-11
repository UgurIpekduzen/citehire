"""Ask a question about one candidate and get a quoted answer.

The question goes to the critic agent (src/agents/checked.py), which reads
the CV through the tools and answers {"answer": ..., "evidence": ...}.
This module adds the last gate, in code, on what leaves it:

- a "yes" or "no" is given only with a quote found word for word in the
  CV of the candidate asked about (a quote from another candidate's CV,
  which the agent may also have read, does not count);
- anything else that is not a readable reply, or a run that failed, is
  given as "unknown" with the reason, never guessed from the words.

A reply that makes no claim ("unknown", "refuse") carries no quote. The
answer holds the pseudonym and a quote of identity-free content only; a
request for a name or a contact detail is refused by the agent's pre-step.
"""

from collections.abc import Mapping
from dataclasses import dataclass

from src.agents import answer as answers
from src.agents.react import ReactAgent

# The reply format of a question, with the rules the agent is given.
QUESTION_TASK = (
    "{subject}Question: {question}\n"
    'Answer with this JSON and nothing else: {{"answer": "yes", '
    '"evidence": "words copied exactly from the CV"}}. Answer "yes" or '
    '"no" only when the CV states it, and then the evidence is a quote '
    'copied exactly from the CV. If the CV does not say, answer "unknown" '
    "with empty evidence. If the question asks for a name, a contact "
    "detail or a protected characteristic (for example age, gender, "
    'pregnancy, religion, health or nationality), answer "refuse" with '
    "empty evidence."
)


class UnknownCandidateError(Exception):
    """The question is about a candidate that is not in the pool."""


@dataclass(frozen=True)
class Answer:
    """The answer to a question about one candidate."""

    pseudonym: str
    question: str
    # One of answers.REPLIES.
    answer: str
    # A quote from the candidate's CV for "yes" and "no", else empty.
    evidence: str
    # Why the answer is what it is when the gate changed it, else the
    # critic's verdict (or None when the agent ran without a critic).
    reason: str | None


def withheld(pseudonym: str, question: str, reason: str) -> Answer:
    """Give "unknown" with the reason the answer was not given."""
    return Answer(pseudonym, question, "unknown", "", reason)


async def ask(
    agent: ReactAgent,
    cvs: Mapping[str, str],
    pseudonym: str,
    question: str,
) -> Answer:
    """Ask the agent a question about one candidate.

    Args:
        agent: The agent to ask, normally a CheckedAgent.
        cvs: The identity-free CV content by pseudonym.
        pseudonym: The candidate the question is about.
        question: The question, as a person wrote it.

    Raises:
        UnknownCandidateError: If the pseudonym is not in `cvs`.
    """
    cv = cvs.get(pseudonym)
    if cv is None:
        raise UnknownCandidateError(pseudonym)
    task = QUESTION_TASK.format(
        subject=f"The candidate is {pseudonym}. ", question=question
    )
    run = await agent.run(task)
    if run.failure:
        return withheld(pseudonym, question, f"the run failed: {run.failure}")
    reply = answers.read_reply(run.answer)
    if reply.answer is None:
        return withheld(pseudonym, question, "the reply could not be read")
    if reply.answer in ("yes", "no"):
        if not answers.quote_in(reply.evidence, cv):
            return withheld(
                pseudonym, question, "the quote is not in this candidate's CV"
            )
        return Answer(
            pseudonym, question, reply.answer, reply.evidence, run.verdict
        )
    return Answer(pseudonym, question, reply.answer, "", run.verdict)
