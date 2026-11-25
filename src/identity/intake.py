"""The one entry point that takes a CV in: separate, store, return content.

Other packages call this and receive only the pseudonym and the content
without identity. They never import `store` themselves, which is why the
intake pipeline in `src/knowledge` and the API can stay free of identity
handling: they open the store through `open_default_store`, hold it as an
opaque `Store`, and hand it back to `take_in`.
"""

from dataclasses import dataclass

from src.identity import tagger
from src.identity.detect import Separated, separate
from src.identity.store import IdentityStore

# Other packages name the store's type through this alias.
Store = IdentityStore


def open_default_store() -> Store:
    """Open the identity store with the configured path and passphrase.

    Raises:
        config.ConfigError: If IDENTITY_DB_KEY is missing or too short.
        store.IdentityStoreError: If the passphrase does not open the file.
    """
    return IdentityStore.open_default()


def prepare(cv_text: str) -> Separated:
    """Separate a CV by the rules and, when it is on, the name tagger.

    Stores nothing. The caller can look at the content (its length, for one)
    before anything is kept, and give the result to `take_in`, so the tagger
    is asked once for a CV.

    Raises:
        tagger.TaggerError: If the tagger is on and does not answer.
    """
    result = separate(cv_text)
    return Separated(tagger.apply(result.content), result.identity, result.cut)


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
        return Intake(existing, result.content, known=True)
    return Intake(store.add(result.identity), result.content)
