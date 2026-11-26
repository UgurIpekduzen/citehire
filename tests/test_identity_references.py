"""The people a CV lists under a references heading.

`Reference: Name` was cut, but the usual layout is a heading and, under it,
one referee after another; their names stayed in the content that goes to
the language model (found 2026-11-26). The expectations were written before
the fix. Every value is made up. Job lines and dates must stay: experience
is counted from them.
"""

import pytest

from src.identity import detect, scan

TOP = "Zerrin Kavaklı\nBackend Developer\nSkills: Python, Docker\n\n"
REFEREE = ("Murat", "Aksoy")

SECTIONS = {
    "one line": "REFERENCES\nMurat Aksoy, CTO, Acme Systems\n",
    "bullet": "Referanslar\n- Murat Aksoy (Acme Systems)\n",
    "stacked": (
        "References:\nMurat Aksoy\nEngineering Manager\nBright Labs\n"
        "+90 532 123 45 67\n"
    ),
    "numbered": "REFERANSLAR\n\n1. Murat Aksoy - Proje Müdürü\n",
    "bar": "Referees\nMurat Aksoy | Bright Labs\n",
    "second of two": (
        "References\nDeniz Yalçın, Bright Labs\nMurat Aksoy, Acme Systems\n"
    ),
}


@pytest.mark.parametrize("section", SECTIONS.values(), ids=SECTIONS.keys())
def test_referee_under_the_heading_is_cut(section: str) -> None:
    """The referee's name goes, whatever the layout under the heading."""
    content = detect.separate(TOP + section).content
    for word in REFEREE:
        assert word not in content


def test_title_and_company_of_a_referee_stay() -> None:
    """Only the person is cut, not the job title or the firm."""
    content = detect.separate(TOP + SECTIONS["stacked"]).content
    assert "Engineering Manager" in content
    assert "Bright Labs" in content


def test_cut_is_counted() -> None:
    """The cut is counted as another person's name."""
    result = detect.separate(TOP + SECTIONS["second of two"])
    assert (detect.PERSON, 2) in result.cut


def test_section_ends_at_the_next_heading() -> None:
    """Lines under the heading that follows are left alone."""
    text = (
        TOP
        + SECTIONS["one line"]
        + "\nEXPERIENCE\nNorthwind Traders, 2019-present\n"
        "Blue Harbor, 03/2015 - 05/2019\n"
    )
    content = detect.separate(text).content
    assert "Northwind Traders, 2019-present" in content
    assert "Blue Harbor, 03/2015 - 05/2019" in content


def test_dated_line_ends_the_section() -> None:
    """A job line with years closes the section even with no heading."""
    text = TOP + SECTIONS["one line"] + "Blue Harbor, 2015 - 2019\n"
    assert "Blue Harbor, 2015 - 2019" in detect.separate(text).content


@pytest.mark.parametrize(
    "text",
    (
        "References available on request\n",
        "REFERENCES\nAvailable on request.\n",
        "Skills: Python\nWrote Reference Documentation for Open Data\n",
    ),
)
def test_text_with_no_referee_is_unchanged(text: str) -> None:
    """A note or a sentence about references cuts nothing."""
    assert detect.separate(TOP + text).content.endswith(text)


def test_scan_flags_a_referee_left_in_a_text() -> None:
    """The scan before a request leaves sees the same layout."""
    assert scan.KIND_PERSON in scan.scan(SECTIONS["one line"])
