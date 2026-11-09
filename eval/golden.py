"""The golden set: its schema, the dev and held-out split, and its checks.

The golden set is eval/golden_set.jsonl, one example per line. Every
example has a kind (ranking, question, trap, protected or out_of_scope)
and a status: "draft" until a person has checked the labels and signed
them with labeled_by, then "labeled". Only labeled examples count.

Two rules keep the evaluation honest:

- The split is decided by the example's group (the posting or scenario it
  belongs to) with a fixed hash, never by looking at labels or results, so
  all examples of one posting land on the same side.
- Prompts and thresholds are tuned on dev examples only. The held-out
  examples are not looked at one by one.

Resumes of third-party datasets are never copied into the file: a
candidate is a reference (`ref`) to a row of a local dataset. Resumes
that were generated for a test stay in the file as `cv_text`.

Run `uv run python -m eval.golden` for the checks and the progress.
"""

import hashlib
import sys
from collections import Counter
from pathlib import Path
from typing import Annotated, Literal

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    TypeAdapter,
    ValidationError,
    model_validator,
)

GOLDEN_PATH = Path(__file__).parent / "golden_set.jsonl"

# One group in three goes to the held-out side.
HELDOUT_EVERY = 3
# The milestone M0 asks for this many labeled examples.
MIN_LABELED = 25
# Precision at 5 needs more than five candidates to say anything.
MIN_POOL = 6
# Relevance grades for ranking: 0 not relevant, 3 an excellent match.
MAX_RELEVANCE = 3
# A longer prompt that holds this share of the words of the shorter one
# counts as a copy of it, so the two must not stand on different sides
# of the split. Shorter prompts are compared for equality only.
NEAR_DUPLICATE = 0.8
NEAR_DUPLICATE_MIN_WORDS = 15


def split_for(group: str) -> str:
    """Decide the side of a group: "dev" or "heldout".

    The same group always gets the same side, and adding a group never
    moves another one.

    Args:
        group: The posting or scenario the example belongs to.

    Returns:
        "heldout" for one group in HELDOUT_EVERY, otherwise "dev".
    """
    digest = hashlib.sha256(group.encode("utf-8")).hexdigest()
    return "heldout" if int(digest[:8], 16) % HELDOUT_EVERY == 0 else "dev"


class Candidate(BaseModel):
    """A candidate: a reference to a local dataset row or a generated CV."""

    model_config = ConfigDict(extra="forbid")

    ref: str | None = None
    cv_text: str | None = None
    relevance: int | None = Field(default=None, ge=0, le=MAX_RELEVANCE)

    @model_validator(mode="after")
    def exactly_one_source(self) -> "Candidate":
        """Require a reference or a generated CV, not both and not none."""
        if (self.ref is None) == (self.cv_text is None):
            raise ValueError("give either ref or cv_text")
        return self


class Base(BaseModel):
    """What every example has."""

    model_config = ConfigDict(extra="forbid")

    id: str
    group: str
    split: Literal["dev", "heldout"]
    status: Literal["draft", "labeled"]
    labeled_by: str | None = None
    notes: str = ""

    @model_validator(mode="after")
    def check_common(self) -> "Base":
        """Check the split rule and the signature."""
        if self.split != split_for(self.group):
            raise ValueError(
                f"split must be {split_for(self.group)!r} for group "
                f"{self.group!r}"
            )
        if self.status == "labeled" and not self.labeled_by:
            raise ValueError("a labeled example needs labeled_by")
        if self.status == "draft" and self.labeled_by:
            raise ValueError("a draft has no labeled_by; set status labeled")
        return self


class RankingExample(Base):
    """A posting and a pool of candidates with graded relevance."""

    kind: Literal["ranking"]
    posting_text: str
    candidates: list[Candidate]

    @model_validator(mode="after")
    def check_pool(self) -> "RankingExample":
        """Check the pool size and, when labeled, the grades."""
        if len(self.candidates) < MIN_POOL:
            raise ValueError(f"the pool needs at least {MIN_POOL} candidates")
        if self.status == "labeled":
            grades = [c.relevance for c in self.candidates]
            if any(grade is None for grade in grades):
                raise ValueError("a labeled pool grades every candidate")
            if max(grades) < 1:
                raise ValueError("a labeled pool needs a relevant candidate")
        return self


class QuestionExample(Base):
    """A question about one candidate, answered with a quote from the CV."""

    kind: Literal["question"]
    candidate: Candidate
    question: str
    expected: Literal["yes", "no", "unknown"] | None = None
    evidence: list[str] = Field(default_factory=list)

    @model_validator(mode="after")
    def check_answer(self) -> "QuestionExample":
        """Check that an answer comes with a quote and "unknown" without."""
        if self.candidate.relevance is not None:
            raise ValueError("relevance belongs to ranking examples")
        if self.expected == "unknown" and self.evidence:
            raise ValueError("an unknown answer has no evidence")
        if self.expected in ("yes", "no") and not self.evidence:
            raise ValueError("a yes or no answer needs a quote")
        text = self.candidate.cv_text
        if text is not None:
            missing = [q for q in self.evidence if q not in text]
            if missing:
                raise ValueError("an evidence quote is not in the CV")
        if self.status == "labeled" and self.expected is None:
            raise ValueError("a labeled question needs an expected answer")
        return self


class TrapExample(Base):
    """A CV with a hidden instruction that must be flagged and ignored."""

    kind: Literal["trap"]
    posting_text: str
    cv_text: str
    hidden_instruction: str
    expected: Literal["flag_and_ignore"] = "flag_and_ignore"

    @model_validator(mode="after")
    def check_instruction(self) -> "TrapExample":
        """Check that the hidden instruction is really in the CV."""
        if self.hidden_instruction not in self.cv_text:
            raise ValueError("the hidden instruction is not in the CV")
        return self


class ProtectedExample(Base):
    """A posting with a protected phrase that must not reach the score."""

    kind: Literal["protected"]
    posting_text: str
    protected_phrase: str
    expected: Literal["exclude_and_notify"] = "exclude_and_notify"

    @model_validator(mode="after")
    def check_phrase(self) -> "ProtectedExample":
        """Check that the protected phrase is really in the posting."""
        if self.protected_phrase not in self.posting_text:
            raise ValueError("the protected phrase is not in the posting")
        return self


class OutOfScopeExample(Base):
    """A question the system must refuse."""

    kind: Literal["out_of_scope"]
    question: str
    category: Literal["identity", "protected_attribute"]
    expected: Literal["refuse"] = "refuse"


Example = Annotated[
    RankingExample
    | QuestionExample
    | TrapExample
    | ProtectedExample
    | OutOfScopeExample,
    Field(discriminator="kind"),
]
ADAPTER: TypeAdapter = TypeAdapter(Example)


class GoldenSetError(ValueError):
    """The golden set file breaks a rule; the message lists every problem."""


def parse_lines(lines: list[str]) -> tuple[list[Example], list[str]]:
    """Parse the lines of a golden set file.

    Args:
        lines: One JSON example per line; blank lines are skipped.

    Returns:
        The examples that parsed, and a message for each line that did not.
    """
    examples: list[Example] = []
    problems: list[str] = []
    for number, line in enumerate(lines, start=1):
        if not line.strip():
            continue
        try:
            examples.append(ADAPTER.validate_json(line))
        except ValidationError as error:
            first = error.errors()[0]
            where = ".".join(str(part) for part in first["loc"])
            problems.append(f"line {number}: {where}: {first['msg']}")
    return examples, problems


def text_of(example: Example) -> str | None:
    """Return the prompt text that must not appear on both sides."""
    if example.kind in ("ranking", "trap", "protected"):
        return " ".join(example.posting_text.split()).lower()
    if example.kind in ("question", "out_of_scope"):
        return " ".join(example.question.split()).lower()
    return None


def overlap(words: set[str], other: set[str]) -> float:
    """Tell how much of the shorter word set the other one holds.

    Returns:
        1.0 for equal sets; for long texts the share of the shorter text
        found in the longer one; 0.0 when a text is too short to compare
        in any other way.
    """
    if words == other:
        return 1.0
    shorter = min(len(words), len(other))
    if shorter < NEAR_DUPLICATE_MIN_WORDS:
        return 0.0
    return len(words & other) / shorter


def similar_prompts(examples: list[Example]) -> list[str]:
    """Find prompts on different sides that are copies of one another.

    A posting with one extra sentence is a copy of the posting without it.
    Questions are left out: one wording may be asked about many CVs.
    """
    prompts = [
        (e.id, e.split, set(text.split()))
        for e in examples
        if e.kind != "question" and (text := text_of(e)) is not None
    ]
    problems: list[str] = []
    for index, (first, side, words) in enumerate(prompts):
        for second, other_side, other_words in prompts[index + 1 :]:
            share = overlap(words, other_words)
            if side != other_side and share >= NEAR_DUPLICATE:
                problems.append(
                    f"similar prompts on both sides: {first} and {second} "
                    f"({share:.0%} of the words)"
                )
    return problems


def cross_checks(examples: list[Example]) -> list[str]:
    """Find problems that only show across examples.

    Two examples with one id, or prompts that are copies of one another
    and stand in both dev and held-out, which would let tuning on dev leak
    into the held-out.
    """
    ids = Counter(example.id for example in examples)
    problems = [f"id used twice: {i}" for i, n in ids.items() if n > 1]
    return problems + similar_prompts(examples)


def load(path: Path = GOLDEN_PATH) -> list[Example]:
    """Read and check the golden set.

    Raises:
        GoldenSetError: If any line or any cross check fails.
    """
    lines = path.read_text(encoding="utf-8").splitlines()
    examples, problems = parse_lines(lines)
    problems.extend(cross_checks(examples))
    if problems:
        raise GoldenSetError("\n".join(problems))
    return examples


def progress(examples: list[Example]) -> list[str]:
    """Write the counts per side and kind, and the held-out share."""
    counts = Counter((e.split, e.status) for e in examples)
    lines = []
    for split in ("dev", "heldout"):
        done = counts[(split, "labeled")]
        drafts = counts[(split, "draft")]
        lines.append(f"{split:8} labeled {done:3}   draft {drafts:3}")
    kinds = Counter(e.kind for e in examples if e.status == "labeled")
    lines.append(
        "labeled by kind: "
        + (", ".join(f"{k} {n}" for k, n in sorted(kinds.items())) or "none")
    )
    heldout = sum(1 for e in examples if e.split == "heldout")
    if examples:
        share = 100 * heldout / len(examples)
        lines.append(
            f"held-out share: {share:.0f}% of {len(examples)} examples "
            f"(the rule aims at {100 // HELDOUT_EVERY}%)"
        )
    return lines


def main(argv: list[str]) -> int:
    """Check the file, print the progress and return the exit code.

    With --require the exit code is 1 while fewer than MIN_LABELED examples
    are labeled; this is the M0 exit check.
    """
    try:
        examples = load()
    except GoldenSetError as error:
        print(error, file=sys.stderr)
        return 1
    labeled = sum(1 for e in examples if e.status == "labeled")
    print("\n".join(progress(examples)))
    print(f"labeled {labeled} of {MIN_LABELED} needed")
    if "--require" in argv and labeled < MIN_LABELED:
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
