"""The one entry point that takes a CV in: separate, store, return content.

Other packages call this and receive only the pseudonym and the content
without identity. They never touch `IdentityStore`, which is why the
intake pipeline in `src/knowledge` can stay free of identity handling.
"""

from dataclasses import dataclass

from src.identity.detect import separate
from src.identity.store import IdentityStore


@dataclass(frozen=True)
class Intake:
    """What the rest of the system gets for one CV."""

    pseudonym: str
    content: str


def take_in(cv_text: str, store: IdentityStore) -> Intake:
    """Separate a CV, store its identity and return the pseudonymous part.

    Args:
        cv_text: The CV text as read from the file.
        store: The open identity store.

    Returns:
        The pseudonym under which the identity is kept, and the content
        with identity replaced by placeholders.
    """
    result = separate(cv_text)
    pseudonym = store.add(result.identity)
    return Intake(pseudonym, result.content)
