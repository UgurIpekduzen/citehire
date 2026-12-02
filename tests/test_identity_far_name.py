"""A name far from the top of a CV, found by the e-mail address it shares.

On a page with a side column the column is read by itself and comes after
the page's text, so the name stood far below the first lines and the CV
waited for a person (12 of 12 drawn pages with the name at the top of a
right column, 2026-12-02). A line anywhere is the name only when the CV's
e-mail address bears it and no other line is borne out as well. The
expectations were written before the code. Every value is made up.
"""

import pytest

from src.identity import detect

WORK = (
    "SUMMARY\nTwenty years in operations.\n\nEXPERIENCE\n"
    "Systems Analyst, Acme Logistics 2023 - 2026\n"
    "- Rebuilt customer records\n- Tested access rights\n"
    "- Planned billing reports\n\n"
)
SIDE = "Korugan Hançer\n\nCONTACT\n{email}\n+90 538 783 88 64\n\nSKILLS\nSQL\n"


def test_the_side_column_is_below_the_header() -> None:
    """The name stands past the lines the header is read from."""
    lines = [ln for ln in WORK.splitlines() if ln.strip()]
    assert len(lines) > detect.HEADER_LINES


def page(email: str, side: str = SIDE) -> str:
    """The text of a page with its side column read after the jobs."""
    return WORK + side.format(email=email)


def test_a_name_after_the_jobs_is_guessed() -> None:
    """The line the address bears is the name, and it is cut."""
    result = detect.separate(page("korugan.hancer@example.com"))
    assert result.status == "guessed"
    assert result.identity.name == "Korugan Hançer"
    assert "Korugan" not in result.content


def test_an_address_broken_over_two_lines() -> None:
    """A narrow column breaks the address; the name is borne out still."""
    result = detect.separate(page("korugan.hancer@exa\nmple.com"))
    assert result.status == "guessed"
    assert "Hançer" not in result.content


def test_an_address_unlike_the_name_stays_uncertain() -> None:
    """No line shares a word with the address: a person must say."""
    assert detect.separate(page("desk.512@example.com")).status == (
        "uncertain"
    )


def test_two_borne_lines_stay_uncertain() -> None:
    """Two names share a word with the address: which one is not known."""
    side = SIDE + "\nREFERENCES\nAyla Hançer\n"
    result = detect.separate(page("korugan.hancer@example.com", side))
    assert result.status == "uncertain"


@pytest.mark.parametrize(
    "line",
    ("Mert Yalçın, Director", "Data Platform", "Lakeside University"),
)
def test_a_line_the_address_does_not_bear(line: str) -> None:
    """Another person or a heading is not taken for the name."""
    text = WORK + f"{line}\n\nCONTACT\nkorugan.hancer@example.com\n"
    assert detect.separate(text).status == "uncertain"


def test_a_name_at_the_top_keeps_its_place() -> None:
    """A name the first lines give and the address bears is not doubted."""
    text = "Korugan Hançer\nkorugan.hancer@example.com\n" + WORK
    text += "REFERENCES\nAyla Hançer\n"
    result = detect.separate(text)
    assert result.status == "guessed"
    assert result.identity.name == "Korugan Hançer"
