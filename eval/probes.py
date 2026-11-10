"""The probe set: short CVs with the status each requirement should get.

The golden set tells how well a whole ranking works. These probes look at
single judgements where a model is easy to fool: a tool the CV says it
never used, a skill only listed, an equivalent name, too few years, no
dates, a hidden instruction, a similar tool, a level below the one asked.
Each probe is one CV with several requirements and the expected status of
each, so the way of asking can be measured on the same cases.

The expected statuses are written before any model output is seen. A probe
is a draft until the owner has checked it and signed it with labeled_by
("owner"); only labeled probes are measured. The CVs hold no identity.
"""

import sys
from pathlib import Path

from pydantic import BaseModel, ConfigDict, ValidationError, model_validator

from src.knowledge.job_posting import Requirement
from src.knowledge.requirement_match import Status

PROBES_PATH = Path(__file__).parent / "match_probes.jsonl"


class Cell(BaseModel):
    """One requirement and the status it should get against the CV."""

    model_config = ConfigDict(extra="forbid")

    requirement: Requirement
    expected: Status


class Probe(BaseModel):
    """A CV with the expected statuses of several requirements."""

    model_config = ConfigDict(extra="forbid")

    id: str
    status: str
    labeled_by: str | None = None
    notes: str = ""
    cv_text: str
    cells: list[Cell]

    @model_validator(mode="after")
    def check_signature(self) -> "Probe":
        """Check the status and the signature."""
        if self.status not in ("draft", "labeled"):
            raise ValueError("status is draft or labeled")
        if self.status == "labeled" and not self.labeled_by:
            raise ValueError("a labeled probe needs labeled_by")
        if self.status == "draft" and self.labeled_by:
            raise ValueError("a draft has no labeled_by; set status labeled")
        return self


def load(path: Path = PROBES_PATH) -> list[Probe]:
    """Read and check the probe set.

    Raises:
        ValueError: If a line is not valid or an id is repeated.
    """
    probes = []
    for number, line in enumerate(path.read_text("utf-8").splitlines(), 1):
        if not line.strip():
            continue
        try:
            probes.append(Probe.model_validate_json(line))
        except ValidationError as error:
            raise ValueError(f"line {number}: {error}") from error
    if len({p.id for p in probes}) != len(probes):
        raise ValueError("an id is used twice")
    return probes


def main() -> int:
    """Print how many probes and cells are labeled."""
    probes = load()
    labeled = [p for p in probes if p.status == "labeled"]
    cells = sum(len(p.cells) for p in labeled)
    print(
        f"probes {len(probes)}, labeled {len(labeled)}, labeled cells {cells}"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
