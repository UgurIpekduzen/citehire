"""The content the tools can see: postings and identity-free CVs.

A workspace holds postings by id and the content of CVs by pseudonym,
plus what was already worked out (extractions and judgements), so that
asking twice does not ask the model twice. It is the only data source of
the tools and of the MCP server.

It holds no identity. A CV enters it after identity separation
(src/identity/intake.py), with the pseudonym as its name. This module does
not import anything from src/identity and a test keeps it that way: the
agent side must not be able to open the identity store.

The MCP server runs as a process of its own and cannot share memory with
the API, so a workspace can be written to and read from a JSON file. The
file is a hand-over, not a store: the persistent store of the profiles is
the repository of the API. The caches are not written to the file.
"""

import json
from dataclasses import dataclass, field
from pathlib import Path

import config
from src.knowledge import job_posting, requirement_match


class WorkspaceError(Exception):
    """The workspace file cannot be used."""


@dataclass
class Workspace:
    """Postings, CV content and the answers already made."""

    postings: dict[str, str] = field(default_factory=dict)
    cvs: dict[str, str] = field(default_factory=dict)
    extractions: dict[str, job_posting.Extraction] = field(
        default_factory=dict
    )
    # Keyed by posting id and CV content, so equal content is judged once.
    judgements: dict[tuple[str, str], requirement_match.CvResult] = field(
        default_factory=dict
    )

    def write(self, path: Path) -> None:
        """Write the postings and the CV content to a JSON file."""
        data = {"postings": self.postings, "cvs": self.cvs}
        path.write_text(
            json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8"
        )

    @classmethod
    def read(cls, path: Path) -> "Workspace":
        """Read a workspace from a JSON file.

        Raises:
            WorkspaceError: If the file is missing, too large, not text,
                not JSON (or nested too deep to read) or does not hold two
                maps of text to text. The message names the kind of fault,
                never the path or the content.
        """
        try:
            if path.stat().st_size > config.MAX_WORKSPACE_BYTES:
                raise WorkspaceError("the workspace file is too large")
            data = json.loads(path.read_text(encoding="utf-8"))
        # Text that is not UTF-8 and JSON that is nested too deep raise
        # UnicodeDecodeError and RecursionError, not the errors above.
        except (OSError, ValueError, RecursionError, MemoryError) as error:
            raise WorkspaceError(
                f"the workspace file cannot be read: {type(error).__name__}"
            ) from error
        for name in ("postings", "cvs"):
            part = data.get(name) if isinstance(data, dict) else None
            if not isinstance(part, dict) or not all(
                isinstance(key, str) and isinstance(value, str)
                for key, value in part.items()
            ):
                raise WorkspaceError(f"the workspace file has no valid {name}")
        return cls(postings=data["postings"], cvs=data["cvs"])
