"""Where the API keeps what it has seen: postings, CV content, judgements.

In memory only. It holds postings, the identity-free content of CVs keyed
by pseudonym, and the judgements already made, so that asking for a
ranking twice does not ask the model twice. A restart empties it; keeping
it on disk comes with the profile stores in M2. Identity is not here: it
lives in the encrypted store, behind `src/identity`.
"""

import uuid
from dataclasses import dataclass, field

from src.knowledge import job_posting, requirement_match


@dataclass
class StoredPosting:
    """A posting and what was extracted from it."""

    text: str
    extraction: job_posting.Extraction


@dataclass
class Repository:
    """The in-memory state of one API instance."""

    postings: dict[str, StoredPosting] = field(default_factory=dict)
    cvs: dict[str, str] = field(default_factory=dict)
    judgements: dict[tuple[str, str], requirement_match.CvResult] = field(
        default_factory=dict
    )

    def add_posting(
        self, text: str, extraction: job_posting.Extraction
    ) -> str:
        """Keep a posting and return its new id."""
        posting_id = "P-" + uuid.uuid4().hex[:8].upper()
        self.postings[posting_id] = StoredPosting(text, extraction)
        return posting_id

    def add_cv(self, pseudonym: str, content: str) -> None:
        """Keep the identity-free content of a CV under its pseudonym."""
        self.cvs[pseudonym] = content
