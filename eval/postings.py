"""The posting set: job postings with the requirements a person expects.

eval/postings.jsonl holds hand-written postings, each with the list of
requirements a careful reader would take from it. It is the reference for
the requirement extraction (CITE-168 and 169), as the golden set is for
ranking. An example is a draft until the owner has checked it and signed
it with labeled_by ("owner"); only labeled examples count.

The split follows the golden set's rule: a fixed hash of the id decides
dev or held-out, never the results. Prompts are tuned on dev only; the
held-out side is read for the final report.

The expected skill may list aliases ("WCAG" for "accessibility testing"),
because a skill has more than one fair name. Postings in other languages
than English are kept with language "tr" and are measured for information
only (the first version measures English; planning document, Ek A, "Dil").
"""

import sys
from pathlib import Path
from typing import Literal

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    ValidationError,
    model_validator,
)

from eval import golden

POSTINGS_PATH = Path(__file__).parent / "postings.jsonl"


class Expected(BaseModel):
    """One requirement a reader expects to find in a posting."""

    model_config = ConfigDict(extra="forbid")

    skill: str = Field(min_length=1)
    aliases: list[str] = []
    importance: Literal["required", "preferred"]
    min_years: int | None = None

    def names(self) -> list[str]:
        """Return every accepted name of the skill."""
        return [self.skill, *self.aliases]


class PostingExample(BaseModel):
    """A posting and what should be extracted from it."""

    model_config = ConfigDict(extra="forbid")

    id: str
    language: Literal["en", "tr"]
    status: Literal["draft", "labeled"]
    labeled_by: str | None = None
    notes: str = ""
    text: str
    expected: list[Expected]
    # Categories of protected phrases the posting contains (as named in
    # src/guardrails/protected.py); empty for most postings.
    protected: list[str] = []

    @property
    def split(self) -> str:
        """Return "dev" or "heldout" by the fixed hash of the id."""
        return golden.split_for(self.id)

    @model_validator(mode="after")
    def check_signature(self) -> "PostingExample":
        """Check the signature and that the expected skills are in the text."""
        if self.status == "labeled" and not self.labeled_by:
            raise ValueError("a labeled example needs labeled_by")
        if self.status == "draft" and self.labeled_by:
            raise ValueError("a draft has no labeled_by; set status labeled")
        lowered = self.text.casefold()
        for item in self.expected:
            if not any(name.casefold() in lowered for name in item.names()):
                raise ValueError(
                    f"{self.id}: {item.skill!r} is not in the posting text"
                )
        return self


def load(path: Path = POSTINGS_PATH) -> list[PostingExample]:
    """Read and check the posting set.

    Raises:
        ValueError: If a line is not valid or an id is repeated.
    """
    examples = []
    for number, line in enumerate(path.read_text("utf-8").splitlines(), 1):
        if not line.strip():
            continue
        try:
            examples.append(PostingExample.model_validate_json(line))
        except ValidationError as error:
            raise ValueError(f"line {number}: {error}") from error
    ids = [e.id for e in examples]
    if len(ids) != len(set(ids)):
        raise ValueError("an id is used twice")
    return examples


def main() -> int:
    """Print the progress of the posting set."""
    examples = load()
    for split in ("dev", "heldout"):
        part = [e for e in examples if e.split == split]
        labeled = sum(e.status == "labeled" for e in part)
        print(f"{split:8} labeled {labeled:3}   draft {len(part) - labeled:3}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
