"""Legal profiles: which protected categories and which field names apply.

A profile is a YAML file in `profiles/` (kvkk, gdpr, ...). It says two
things, and the code only reads them:

- the protected categories: phrases in a posting that may not become a
  requirement (what each category looks for is in `categories.yaml`);
- the field allow-lists: the names a reply about candidates ("output") or
  a request that leaves the machine ("outside") may carry. A name that is
  not listed is refused by `Profile.screen`, which reports the names and
  never the values.

A new jurisdiction is a new file; no code changes. A profile cannot weaken
the identity separation: one that lists an identity field (name, e-mail,
phone, links, a photo, a birth date) or a protected personal characteristic
in an allow-list does not load, so the hard rule survives a careless edit.

What this module does not do: judge whether a profile is legally right (the
files say they are technical profiles, not legal advice), and cover wording
in any language but English and Turkish (the catalog has a pattern for each).
"""

import functools
import re
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml
from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    ValidationError,
    field_validator,
)

import config

PROFILES_DIR = Path(__file__).parent / "profiles"
CATALOG_PATH = Path(__file__).parent / "categories.yaml"

DESTINATIONS = ("output", "outside")
NAME = re.compile(r"^[a-z][a-z0-9_-]*$")
FIELD = re.compile(r"^[a-z][a-z0-9_]*$")

# Names that say who a person is or a protected characteristic of them. No
# profile may allow one in a reply or in an outside request: identity is
# opened only by an approved action (src/approval), and a protected
# characteristic never reaches an output at all.
FORBIDDEN_FIELDS = frozenset(
    {
        "name",
        "full_name",
        "first_name",
        "last_name",
        "surname",
        "email",
        "emails",
        "phone",
        "phones",
        "telephone",
        "mobile",
        "link",
        "links",
        "linkedin",
        "address",
        "photo",
        "picture",
        "birth_date",
        "birthdate",
        "birthday",
        "date_of_birth",
        "nationality",
        "gender",
        "age",
        "marital_status",
        "religion",
        "ethnicity",
        "disability",
        "health",
    }
)


class ProfileError(Exception):
    """A profile or the catalog could not be read or is not valid."""


class FieldNotAllowedError(Exception):
    """A reply or a request carries a name the profile does not allow."""

    def __init__(self, profile: str, destination: str, names: list[str]):
        """Keep the names (never the values) that were refused."""
        self.profile = profile
        self.destination = destination
        self.names = names
        super().__init__(
            f"profile {profile}: not allowed in {destination}: "
            + ", ".join(names)
        )


class FieldsFile(BaseModel):
    """The field allow-lists as written in a profile file."""

    model_config = ConfigDict(extra="forbid")
    output: list[str]
    outside: list[str]

    @field_validator("output", "outside")
    @classmethod
    def plain_and_not_identity(cls, names: list[str]) -> list[str]:
        """Allow plain names only, never an identity field, no repeats."""
        for name in names:
            if not FIELD.match(name):
                raise ValueError(f"not a plain field name: {name!r}")
            if name in FORBIDDEN_FIELDS:
                raise ValueError(
                    f"{name!r} is an identity or protected field and can "
                    "not be allowed"
                )
        if len(set(names)) != len(names):
            raise ValueError("a name is listed twice")
        return names


class ProfileFile(BaseModel):
    """A profile file, checked before it is used."""

    model_config = ConfigDict(extra="forbid")
    name: str = Field(pattern=NAME.pattern)
    title: str
    protected_categories: list[str] = Field(min_length=1)
    fields: FieldsFile


@dataclass(frozen=True)
class Profile:
    """One legal profile, ready to use."""

    name: str
    title: str
    categories: tuple[str, ...]
    output: frozenset[str]
    outside: frozenset[str]

    def protected(self, text: str) -> list[str]:
        """Name the categories of this profile that a text touches.

        The order is the catalog's, so the same text always gives the same
        list.
        """
        patterns = catalog()
        texts = spellings(text)
        return [
            name
            for name, pattern in patterns.items()
            if name in self.categories
            and any(pattern.search(each) for each in texts)
        ]

    def protected_spans(self, text: str) -> list[tuple[int, int, str]]:
        """Find where a text touches a category: (start, end, category).

        The text is matched as it is and lowered the Turkish way when that
        keeps every position (a capital dotted I changes the length, and
        such a text is matched as it is only).
        """
        found: set[tuple[int, int, str]] = set()
        for each in spellings(text):
            if len(each) != len(text):
                continue
            for name, pattern in catalog().items():
                if name in self.categories:
                    found.update(
                        (m.start(), m.end(), name)
                        for m in pattern.finditer(each)
                    )
        return sorted(found)

    def allowed(self, destination: str) -> frozenset[str]:
        """Return the names allowed for "output" or "outside"."""
        if destination not in DESTINATIONS:
            raise ValueError(f"unknown destination: {destination}")
        return self.output if destination == "output" else self.outside

    def screen(self, destination: str, payload: Any) -> None:
        """Refuse a payload that carries a name the profile does not allow.

        Walks dicts and lists at any depth and looks at the keys only; the
        values are never read or printed.

        Raises:
            FieldNotAllowedError: Naming every refused key.
        """
        allowed = self.allowed(destination)
        refused = sorted(set(keys_of(payload)) - allowed)
        if refused:
            raise FieldNotAllowedError(self.name, destination, refused)


def keys_of(payload: Any) -> list[str]:
    """Collect every key of the dicts inside a payload, at any depth."""
    if isinstance(payload, Mapping):
        found = [str(key) for key in payload]
        for value in payload.values():
            found.extend(keys_of(value))
        return found
    if isinstance(payload, list | tuple):
        return [key for item in payload for key in keys_of(item)]
    return []


def spellings(text: str) -> tuple[str, ...]:
    """Return the text as it is and lowered the Turkish way.

    Python lowers "I" to "i" and "İ" to "i" plus a combining dot, so
    "KADIN" and "EVLİ" would miss a Turkish pattern. The Turkish way maps
    "I" to "ı" and "İ" to "i". Both spellings are matched: the Turkish one
    would turn the capital I of an English word into "ı".
    """
    turkish = text.replace("İ", "i").replace("I", "ı").lower()
    return (text, turkish)


CATEGORY_KEYS = frozenset({"en", "tr", "source"})


@functools.cache
def entries() -> dict[str, dict[str, str]]:
    """Read the category catalog: name to its en, tr and source texts."""
    try:
        raw = yaml.safe_load(CATALOG_PATH.read_text(encoding="utf-8"))
    except (OSError, yaml.YAMLError) as error:
        raise ProfileError(
            f"the category catalog did not load: {error}"
        ) from error
    if not isinstance(raw, dict) or not raw:
        raise ProfileError("the category catalog is empty")
    found: dict[str, dict[str, str]] = {}
    for name, entry in raw.items():
        if not isinstance(name, str) or not FIELD.match(name):
            raise ProfileError(f"bad category name in the catalog: {name!r}")
        if not isinstance(entry, dict) or set(entry) != CATEGORY_KEYS:
            raise ProfileError(
                f"category {name}: needs exactly the keys "
                f"{', '.join(sorted(CATEGORY_KEYS))}"
            )
        if any(
            not isinstance(text, str) or not text.strip()
            for text in entry.values()
        ):
            raise ProfileError(f"category {name}: a key is empty")
        found[name] = {key: str(text) for key, text in entry.items()}
    return found


@functools.cache
def catalog() -> dict[str, re.Pattern[str]]:
    """Return name to compiled pattern (English and Turkish), in order."""
    patterns = {}
    for name, entry in entries().items():
        try:
            patterns[name] = re.compile(
                f"(?:{entry['en']})|(?:{entry['tr']})", re.IGNORECASE
            )
        except re.error as error:
            raise ProfileError(
                f"category {name}: bad pattern: {error}"
            ) from error
    return patterns


def sources() -> dict[str, str]:
    """Return the law each category rests on, as the catalog says it."""
    return {name: entry["source"] for name, entry in entries().items()}


def available(directory: Path = PROFILES_DIR) -> list[str]:
    """List the profiles in a folder; files starting with _ are not any."""
    return sorted(
        path.stem
        for path in directory.glob("*.yaml")
        if not path.name.startswith("_")
    )


def load(name: str, directory: Path = PROFILES_DIR) -> Profile:
    """Read one profile by name and check it.

    Raises:
        ProfileError: If the name is not a plain name, the file is missing
            or not valid YAML, it breaks a rule (see ProfileFile), the name
            inside differs from the file name, or it names a category the
            catalog does not have.
    """
    if not NAME.match(name):
        raise ProfileError(f"not a profile name: {name!r}")
    path = directory / f"{name}.yaml"
    if not path.is_file():
        raise ProfileError(
            f"no profile named {name!r}; available: "
            + (", ".join(available(directory)) or "none")
        )
    try:
        raw = yaml.safe_load(path.read_text(encoding="utf-8"))
        parsed = ProfileFile.model_validate(raw)
    except (OSError, yaml.YAMLError, ValidationError) as error:
        raise ProfileError(f"profile {name} is not valid: {error}") from error
    if parsed.name != name:
        raise ProfileError(
            f"profile file {name}.yaml says its name is {parsed.name!r}"
        )
    unknown = [c for c in parsed.protected_categories if c not in catalog()]
    if unknown:
        raise ProfileError(
            f"profile {name} names unknown categories: {', '.join(unknown)}"
        )
    if len(set(parsed.protected_categories)) != len(
        parsed.protected_categories
    ):
        raise ProfileError(f"profile {name} lists a category twice")
    return Profile(
        name=parsed.name,
        title=parsed.title,
        categories=tuple(parsed.protected_categories),
        output=frozenset(parsed.fields.output),
        outside=frozenset(parsed.fields.outside),
    )


@functools.cache
def load_cached(name: str) -> Profile:
    """Read a profile of the shipped folder once."""
    return load(name)


def active() -> Profile:
    """Return the profile that LEGAL_PROFILE names (kvkk when unset)."""
    return load_cached(config.legal_profile())
