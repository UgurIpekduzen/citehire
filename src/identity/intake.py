"""The one entry point that takes a CV in: separate, store, return content.

Other packages call this and receive only the pseudonym and the content
without identity. They never import `store` themselves, which is why the
intake pipeline in `src/knowledge` and the API can stay free of identity
handling: they open the store through `open_default_store`, hold it as an
opaque `Store`, and hand it back to `take_in`.
"""

from dataclasses import dataclass

from src.identity.detect import separate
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


@dataclass(frozen=True)
class Intake:
    """What the rest of the system gets for one CV."""

    pseudonym: str
    content: str


def take_in(cv_text: str, store: Store) -> Intake:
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
