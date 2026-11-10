"""Find identity fields in a CV text and separate them from the content.

A CV comes in as one text. This module returns two things: the content,
where every identity value is replaced by a placeholder, and the identity
record, which holds the removed values. Only the content may go on to the
language model, the scoring step and the logs (CLAUDE.md, working rule 6);
the record goes to the encrypted store (CITE-174).

What is found:

- e-mail addresses, phone numbers (10 to 15 digits) and links (with a
  scheme, `www.`, or a known profile site such as linkedin.com);
- the candidate's name, from the top of the CV only: a labeled line
  ("Name: ...") or a short line of capitalised words among the first
  lines. Once a name is known, each of its words is removed from the rest
  of the text as well, so "Mia" in a sentence goes too.

What is not found, and the caller must not rely on this module for it:
street addresses, other people's names (a reference, a manager), a name
that is not at the top, dates of birth. The leak test with known values
(CITE-175) is the safety net; this module is the first filter, not the
only one.

Rule-based on purpose: it needs no model and no GPU, behaves the same
every time, and its misses can be listed and tested.
"""

import re
import unicodedata
from dataclasses import dataclass, field

NAME = "[NAME]"
EMAIL = "[EMAIL]"
PHONE = "[PHONE]"
LINK = "[LINK]"

EMAIL_PATTERN = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
LINK_PATTERN = re.compile(
    r"(?:https?://|www\.)[^\s,;)>\]]+"
    r"|\b(?:[\w-]+\.)?(?:linkedin|github|gitlab|twitter|facebook|"
    r"instagram|medium|behance|dribbble|xing)\.(?:com|net|org|io)"
    r"(?:/[^\s,;)>\]]*)?",
    re.IGNORECASE,
)
PHONE_PATTERN = re.compile(r"(?<![\w])\+?\(?\d[\d\s().-]{7,}\d")
MIN_PHONE_DIGITS = 10
MAX_PHONE_DIGITS = 15
# "2019 - 2023" and "2019-2023, 2024" are date ranges, not phone numbers.
YEAR_GROUP = re.compile(r"(?:19|20)\d\d")

# The name is looked for among this many non-empty lines at the top.
HEADER_LINES = 6
MAX_NAME_WORDS = 4
MAX_NAME_LINE = 40
WORD = r"[^\W\d_]+(?:['’.-][^\W\d_]+)*\.?"
LABELED_NAME = re.compile(
    r"^\s*(?:full name|name|ad soyad|adı soyadı|isim)\s*[:\-]\s*(.+?)\s*$",
    re.IGNORECASE,
)
# Lower-case parts inside a surname ("van der Berg", "bin Salman").
PARTICLES = frozenset(
    "van von der den de da di del della la le bin ibn al el du dos das do"
    " ter ten".split()
)
# Words that make a line a heading or a job title, never a name.
NOT_NAME_WORDS = frozenset(
    """
    summary profile objective experience education skills projects
    contact resume curriculum vitae cv languages certifications references
    senior junior lead principal staff head chief intern trainee
    engineer developer manager analyst designer specialist consultant
    scientist architect administrator director officer assistant
    technician coordinator supervisor representative accountant nurse
    teacher writer editor researcher
    mühendis geliştirici yönetici analist uzman danışman
    """.split()
)


@dataclass(frozen=True, repr=False)
class IdentityRecord:
    """The identity values taken out of one CV.

    The representation shows counts only, so that a record that ends up
    in a log line or a failed assertion does not print the values.
    """

    name: str | None = None
    emails: tuple[str, ...] = ()
    phones: tuple[str, ...] = ()
    links: tuple[str, ...] = ()

    def __repr__(self) -> str:
        """Describe the record without its values."""
        return (
            f"IdentityRecord(name={'set' if self.name else 'none'}, "
            f"emails={len(self.emails)}, phones={len(self.phones)}, "
            f"links={len(self.links)})"
        )


@dataclass(frozen=True)
class Separated:
    """A CV split into its content and its identity record."""

    content: str
    identity: IdentityRecord = field(default_factory=IdentityRecord)


def is_phone(candidate: str) -> bool:
    """Tell whether a matched digit run is a phone number.

    It must hold 10 to 15 digits and must not be a run of years.
    """
    digits = sum(ch.isdigit() for ch in candidate)
    if not MIN_PHONE_DIGITS <= digits <= MAX_PHONE_DIGITS:
        return False
    groups = re.findall(r"\d+", candidate)
    return not all(YEAR_GROUP.fullmatch(group) for group in groups)


def looks_like_name(line: str, labeled: bool = False) -> bool:
    """Tell whether a line is a person's name.

    A bare line must be 2-4 words, each capitalised; lower-case parts
    such as "van" or "der" are allowed between two capitalised words.
    A line that follows a label ("Name: ...") is already known to be a
    name, so it only has to be made of 1-5 words that are not headings.
    """
    text = line.strip()
    if not text or len(text) > MAX_NAME_LINE:
        return False
    words = text.split()
    limits = (1, MAX_NAME_WORDS + 1) if labeled else (2, MAX_NAME_WORDS)
    if not limits[0] <= len(words) <= limits[1]:
        return False
    for position, word in enumerate(words):
        if not re.fullmatch(WORD, word):
            return False
        if word.lower().strip(".") in NOT_NAME_WORDS:
            return False
        if labeled or word[0].isupper() or word.isupper():
            continue
        inside = 0 < position < len(words) - 1
        if not (inside and word.lower() in PARTICLES):
            return False
    return True


def find_name(text: str) -> str | None:
    """Find the candidate's name at the top of the CV, or None."""
    lines = [ln for ln in text.splitlines() if ln.strip()][:HEADER_LINES]
    for line in lines:
        labeled = LABELED_NAME.match(line)
        if labeled and looks_like_name(labeled.group(1), labeled=True):
            return labeled.group(1).strip()
    for line in lines:
        if looks_like_name(line):
            return line.strip()
    return None


def take_phones(text: str) -> tuple[str, list[str]]:
    """Replace the phone numbers in a text; return the text and the numbers."""
    found: list[str] = []
    pieces = []
    last = 0
    for match in PHONE_PATTERN.finditer(text):
        if is_phone(match.group(0)):
            pieces.append(text[last : match.start()])
            pieces.append(PHONE)
            found.append(match.group(0).strip())
            last = match.end()
    pieces.append(text[last:])
    return "".join(pieces), found


def take_pattern(
    text: str, pattern: re.Pattern[str], placeholder: str
) -> tuple[str, list[str]]:
    """Replace every match of a pattern; return the text and the matches."""
    found = [match.group(0).strip() for match in pattern.finditer(text)]
    return pattern.sub(placeholder, text), found


def remove_name_words(text: str, name: str) -> str:
    """Replace each word of the name wherever it stands in the text.

    Case is ignored and only whole words match, so "Mia" goes but
    "Miami" stays. Neighbouring placeholders are merged.
    """
    text = re.sub(re.escape(name), NAME, text, flags=re.IGNORECASE)
    for word in re.findall(WORD, name):
        word = word.strip(".")
        if len(word) >= 2:
            text = re.sub(
                rf"(?<!\w){re.escape(word)}(?!\w)",
                NAME,
                text,
                flags=re.IGNORECASE,
            )
    # A single capital letter with a dot beside a name is a middle initial
    # of that name ("Hans D. Tröst"), so it goes with it. Only spaces and
    # tabs are merged, so line breaks are kept.
    mark = re.escape(NAME)
    text = re.sub(rf"{mark}[ \t]+[^\W\d_]\.(?=\W|$)", NAME, text)
    text = re.sub(rf"(?<!\w)[^\W\d_]\.[ \t]+{mark}", NAME, text)
    return re.sub(rf"{mark}(?:[ \t]+{mark})+", NAME, text)


def separate(text: str) -> Separated:
    """Split a CV text into content without identity and the identity record.

    Args:
        text: The CV text, as read from the file.

    Returns:
        The content with placeholders in place of every found value, and
        the record of what was removed. The text is normalised to NFC
        first, so an accent typed as two characters is matched like the
        one-character form. A CV without any identity value comes back
        unchanged otherwise.
    """
    text = unicodedata.normalize("NFC", text)
    name = find_name(text)
    body, emails = take_pattern(text, EMAIL_PATTERN, EMAIL)
    body, links = take_pattern(body, LINK_PATTERN, LINK)
    body, phones = take_phones(body)
    if name:
        body = remove_name_words(body, name)
    record = IdentityRecord(
        name=name,
        emails=tuple(emails),
        phones=tuple(phones),
        links=tuple(links),
    )
    return Separated(body, record)
