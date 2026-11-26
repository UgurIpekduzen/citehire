"""The one entry point that takes a CV in: separate, store, return content.

Other packages call this and receive only the pseudonym and the content
without identity. They never import `store` themselves, which is why the
intake pipeline in `src/knowledge` and the API can stay free of identity
handling: they open the store through `open_default_store`, hold it as an
opaque `Store`, and hand it back to `take_in`.
"""

from dataclasses import dataclass, replace

from src.identity import tagger
from src.identity.detect import (
    CONFIRMED,
    UNCERTAIN,
    Known,
    Separated,
    leftover,
    redact,
    separate,
)
from src.identity.store import IdentityStore

# Other packages name the store's type, what a person typed and the two
# states they act on through these.
Store = IdentityStore
__all__ = ["CONFIRMED", "UNCERTAIN", "Known", "Store"]


def open_default_store() -> Store:
    """Open the identity store with the configured path and passphrase.

    Raises:
        config.ConfigError: If IDENTITY_DB_KEY is missing or too short.
        store.IdentityStoreError: If the passphrase does not open the file.
    """
    return IdentityStore.open_default()


class IdentityLeftError(Exception):
    """A value given with the CV is still in its content."""


def prepare(cv_text: str, known: Known | None = None) -> Separated:
    """Separate a CV by the rules and, when it is on, the name tagger.

    With `known`, what a person typed about the candidate, the content is
    checked once more for those values and the CV is refused when one is
    left. Stores nothing. The caller can look at the content (its length,
    for one) before anything is kept, and give the result to `take_in`, so
    the tagger is asked once for a CV.

    Raises:
        tagger.TaggerError: If the tagger is on and does not answer.
        IdentityLeftError: If a given value survived the cuts; the message
            names the kinds, never the value.
    """
    result = separate(cv_text, known)
    content = tagger.apply(result.content)
    if known:
        checked(content, known)
    return replace(result, content=content)


def checked(content: str, known: Known) -> str:
    """Return the content, or refuse it when a given value is left."""
    left = leftover(content, known)
    if left:
        raise IdentityLeftError(
            "the CV still holds a value given with it: "
            + ", ".join(sorted(left))
        )
    return content


def confirm(
    pseudonym: str, known: Known, content: str, store: IdentityStore
) -> str:
    """Take an identity typed for a CV already in the pool.

    Args:
        pseudonym: The candidate.
        known: What was typed; the name is required.
        content: The CV's content as kept.
        store: The open identity store.

    Returns:
        The content with the typed values cut.

    Raises:
        IdentityLeftError: If a typed value survived; nothing is changed.
    """
    cleared = checked(redact(content, known), known)
    store.confirm(pseudonym, known.name or "", known.email, known.phone)
    return cleared


def content_of(cv_text: str) -> str:
    """Return a CV's text with identity replaced, storing nothing."""
    return prepare(cv_text).content


@dataclass(frozen=True)
class Intake:
    """What the rest of the system gets for one CV."""

    pseudonym: str
    content: str
    # True when the same person was already in the store: the CV then
    # takes that pseudonym instead of a new one.
    known: bool = False
    # How far the name can be trusted (`detect.separate`).
    status: str = UNCERTAIN


def take_in(
    cv_text: str, store: Store, prepared: Separated | None = None
) -> Intake:
    """Separate a CV, store its identity and return the pseudonymous part.

    Args:
        cv_text: The CV text as read from the file.
        store: The open identity store.
        prepared: The result of `prepare` for this text, when the caller
            already has it; made here when not given.

    Returns:
        The pseudonym under which the identity is kept (the existing one
        when the same person is already there), and the content with
        identity replaced by placeholders.
    """
    result = prepared if prepared is not None else prepare(cv_text)
    existing = store.find(result.identity)
    if existing is not None:
        return Intake(
            existing, result.content, known=True, status=result.status
        )
    return Intake(
        store.add(result.identity), result.content, status=result.status
    )
