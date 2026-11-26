"""The candidate's name at the top of a CV, under a title or in markup.

A job title above the name was taken for the name: the real name stayed in
the content that goes to the language model, the title was stored as the
identity and its words were cut from the whole CV (found 2026-11-26 by
reading the rules and trying them with made-up values). The same top lines
hide the name when it is written in markdown or HTML, with a certificate or
a title behind it, or as two labeled fields.

The expectations were written before any fix. Every value is made up. A
name that is not among the first lines stays a known limit of
`detect.py` and is not tested here.
"""

import pytest

from src.identity import detect

BODY = (
    "\nBackend Developer, Acme Systems, 2019-present\n"
    "Worked as product manager and process owner\n"
    "Studied machine learning\n"
    "Skills: Python, Docker\n"
)
FIRST, LAST = "Zerrin", "Kavaklı"
FULL = f"{FIRST} {LAST}"

TITLES_ABOVE = (
    "Product Owner",
    "Yazılım Mühendisi",
    "Machine Learning",
    "İnsan Kaynakları Uzmanı",
)
HEADERS = {
    "markdown heading": f"# {FULL}",
    "bold": f"**{FULL}**",
    "table cell": f"<td>{FULL}</td>",
    "certificate after": f"{FULL}, PMP",
    "title after": f"{FULL} - Backend Developer",
    "two labels": f"Ad: {FIRST}\nSoyad: {LAST}",
}


def assert_name_gone(result: detect.Separated) -> None:
    """Neither word of the made-up name stays in the content."""
    content = result.content.lower()
    assert FIRST.lower() not in content
    assert LAST.lower() not in content


@pytest.mark.parametrize("title", TITLES_ABOVE)
def test_name_under_a_title_is_cut(title: str) -> None:
    """The name goes and the record holds it, not the title above it."""
    result = detect.separate(f"{title}\n{FULL}{BODY}")
    assert_name_gone(result)
    assert result.identity.name == FULL


@pytest.mark.parametrize("title", TITLES_ABOVE)
def test_title_words_stay_in_the_content(title: str) -> None:
    """A title above the name is not cut from the CV's lines."""
    result = detect.separate(f"{title}\n{FULL}{BODY}")
    assert "product manager and process owner" in result.content
    assert "Studied machine learning" in result.content


@pytest.mark.parametrize("header", HEADERS.values(), ids=HEADERS.keys())
def test_name_in_a_marked_header_is_cut(header: str) -> None:
    """Markup, a tail or two labels do not hide the name."""
    result = detect.separate(header + BODY)
    assert_name_gone(result)
    assert result.identity.name == FULL


def test_name_above_a_title_still_works() -> None:
    """The ordinary header, name first, is unchanged by a fix."""
    result = detect.separate(f"{FULL}\nProduct Owner{BODY}")
    assert_name_gone(result)
    assert result.identity.name == FULL
    assert "product manager and process owner" in result.content


def test_cv_without_a_name_keeps_its_titles() -> None:
    """A title alone at the top must not be taken for a person."""
    result = detect.separate(f"Product Owner{BODY}")
    assert result.identity.name is None
    assert result.content.startswith("Product Owner")


@pytest.mark.parametrize(
    "line",
    (
        "BSc Mathematics, Bright University, 2001 - 2005",
        "Scrum Master, Acme Systems",
        "Studied Business Administration",
    ),
)
def test_degree_or_job_line_is_not_a_name(line: str) -> None:
    """A degree or a job line under other lines is nobody's name."""
    result = detect.separate(f"Backend Developer\nSkills: Git\n{line}\n")
    assert result.identity.name is None
    assert line in result.content


def test_email_tells_the_name_from_an_unknown_title() -> None:
    """Under a title no list knows, the line the address names is taken."""
    text = f"Growth Hacker\n{FULL}\nzerrin.k@example.com{BODY}"
    result = detect.separate(text)
    assert result.identity.name == FULL
    assert_name_gone(result)
