"""The headings a CV is parted by, for every reader of its text.

The structure of a CV (`knowledge/cv_structure.py`) and the identity
separation (`identity/detect.py`) both need to know where a part begins, and
each had a table of its own; this is the one table. It lives outside both so
that the identity side takes nothing from the side that talks to the model.

What this does not do: find a part with no heading, or a heading the table
does not list.
"""

import re
from typing import Literal

SectionKind = Literal["experience", "education", "skills", "other"]

# Heading words, compared after `heading_key`. Turkish headings are
# written without accents there ("egitim"), as a CV may drop them.
HEADINGS: dict[str, SectionKind] = {
    "experience": "experience",
    "work experience": "experience",
    "professional experience": "experience",
    "employment": "experience",
    "employment history": "experience",
    "deneyim": "experience",
    "is deneyimi": "experience",
    "is deneyimleri": "experience",
    "education": "education",
    "egitim": "education",
    "egitim bilgileri": "education",
    "skills": "skills",
    "technical skills": "skills",
    "key skills": "skills",
    "yetenekler": "skills",
    "beceriler": "skills",
    "teknik beceriler": "skills",
    "teknik yetkinlikler": "skills",
    "yetkinlikler": "skills",
    "technical stack": "skills",
    "tech stack": "skills",
    "summary": "other",
    "profile": "other",
    "about me": "other",
    "ozet": "other",
    "hakkimda": "other",
    "languages": "other",
    "diller": "other",
    "references": "other",
    "referees": "other",
    "referanslar": "other",
    "certifications": "other",
    "certificates": "other",
    "sertifikalar": "other",
    "projects": "other",
    "selected projects": "other",
    "projeler": "other",
    "publications": "other",
    "selected publications": "other",
    "yayinlar": "other",
    "interests": "other",
    "hobbies": "other",
    "hobiler": "other",
    "awards": "other",
    "oduller": "other",
    "volunteering": "other",
    "activities": "other",
    "contact": "other",
    "iletisim": "other",
}
# A real heading is short; a long line that starts with "Skills" is text.
MAX_HEADING_CHARS = 40


def heading_key(line: str) -> str:
    """Reduce a line to the form the heading table uses.

    Drops accents of Turkish letters, case, punctuation and extra spaces,
    so "İş Deneyimi:" and "IS DENEYIMI" both give "is deneyimi".
    """
    plain = line.replace("İ", "i").replace("I", "i").casefold()
    for accented, ascii_letter in zip("çğıöşü", "cgiosu", strict=True):
        plain = plain.replace(accented, ascii_letter)
    return re.sub(r"\s+", " ", re.sub(r"[^a-z ]", " ", plain)).strip()


def heading_kind(line: str) -> SectionKind | None:
    """Return the kind a line names as a heading, or None for plain text."""
    stripped = line.strip()
    if not stripped or len(stripped) > MAX_HEADING_CHARS:
        return None
    return HEADINGS.get(heading_key(stripped))


def parts(text: str) -> list[list[str]]:
    """Return the lines before the first heading, then one list a section."""
    found: list[list[str]] = [[]]
    for line in text.split("\n"):
        if heading_kind(line):
            found.append([])
        found[-1].append(line)
    return found


def reversed_sections(text: str) -> str:
    """Return the text with its sections in the opposite order.

    The lines above the first heading stay where they are. A text with no
    heading comes back as it was (its blank lines may be tidied).
    """
    top, *sections = parts(text)
    blocks = [top, *sections[::-1]]
    return "\n\n".join(
        "\n".join(block).strip("\n") for block in blocks if block
    )
