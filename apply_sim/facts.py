"""The facts a job site shows about a posting that the API does not keep.

The API holds a title and a text. A job site shows more on every card: the
company, the city, how the work is done, the level and how long ago the
posting went up. This module makes them up, the same every time for the same
posting (the id is hashed), so a page and a reload agree and a test can name
them. The level is read from the years the text asks for when it names any,
and work that cannot be done from home is shown as on site.

They are sample data of the simulation, like the postings themselves: no
company here is real, and nothing here is sent to the application.

What it does not do: read a company or a place out of a posting, or know
whether a posting is really old.
"""

import hashlib
import re
from dataclasses import dataclass

# No name says a trade: a posting gets one by its id, and a software company
# asking for a warehouse supervisor looked wrong.
COMPANIES = (
    "Kuzey Grup",
    "Mavi Dal Holding",
    "Ege Ortaklık",
    "Anka Grup",
    "Pusula Holding",
    "Lale Ortaklık",
)
CITIES = ("İstanbul", "Ankara", "İzmir", "Bursa")
WORK_KINDS = ("office", "hybrid", "remote")
LEVELS = ("junior", "mid", "senior")
MAX_DAYS_AGO = 21
YEARS = re.compile(r"(\d+)\s*\+?\s*(?:years|yıl)", re.IGNORECASE)
# Words of work that is done where the goods or the people are, so such a
# posting is never shown as remote or hybrid.
ON_SITE = re.compile(r"\b(?:warehouse|forklift|depo|vardiya)\b", re.IGNORECASE)
TURKISH = str.maketrans("çğıöşüÇĞİÖŞÜ", "cgiosuCGIOSU")


@dataclass(frozen=True)
class Facts:
    """What the site shows about one posting beside its title and text."""

    company: str
    slug: str
    city: str
    work: str
    level: str
    days_ago: int


def slug_of(company: str) -> str:
    """Return the address form of a company name: lower case, no accents."""
    plain = company.translate(TURKISH).lower()
    return re.sub(r"[^a-z0-9]+", "-", plain).strip("-")


def level_from(text: str, number: int) -> str:
    """Read the level from the years a text asks for, else take a pick."""
    years = [int(m) for m in YEARS.findall(text)]
    if years:
        most = max(years)
        return "junior" if most < 2 else "mid" if most < 5 else "senior"
    return LEVELS[number % len(LEVELS)]


def facts_of(posting_id: str, text: str = "") -> Facts:
    """Return the facts of a posting, always the same for the same id."""
    digest = hashlib.sha256(posting_id.encode()).digest()
    company = COMPANIES[digest[0] % len(COMPANIES)]
    return Facts(
        company=company,
        slug=slug_of(company),
        city=CITIES[digest[1] % len(CITIES)],
        work=(
            "office"
            if ON_SITE.search(text)
            else WORK_KINDS[digest[2] % len(WORK_KINDS)]
        ),
        level=level_from(text, digest[3]),
        days_ago=1 + digest[4] % MAX_DAYS_AGO,
    )
