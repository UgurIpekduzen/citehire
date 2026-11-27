"""Identity given with a CV: removed as given, not guessed.

The name was guessed from the first lines of the OCR text, so a town or a
slogan above it, a name line the OCR model did not read, or a three-letter
surname left the name in the content (found 2026-11-26). A person who
uploads or applies can give the name, e-mail and phone; what is given is
removed in every spelling the separation knows, stored as given, and
checked again by a second method before the CV is kept. The expectations
were written before the code. Every value is made up.
"""

import pytest

from src.identity import detect, intake

JOB = (
    "Backend Developer, Acme Systems, May 2019 - May 2021\n"
    "Open source work at the Istanbul office\n"
)
KNOWN = detect.Known("Zerrin Koç", "zerrin.koc@example.com", "0532 201 45 67")


def separate(text: str, known: detect.Known = KNOWN) -> detect.Separated:
    """Separate a CV with the given identity."""
    return detect.separate(text, known)


@pytest.mark.parametrize(
    "head",
    (
        "Istanbul Turkey\nZerrin Koç",
        "Open To Work\nZerrin Koç",
        "Teknik Lider\nZerrin Koç",
        "",
    ),
)
def test_given_name_goes_whatever_stands_above(head: str) -> None:
    """The given name goes and nothing above it is cut as a name."""
    result = separate(f"{head}\n{JOB}Koç led it, zerrin koc wrote it\n")
    assert "Zerrin" not in result.content
    assert "koç" not in result.content.lower()
    assert "koc" not in result.content.lower()
    assert JOB in result.content
    assert result.identity.name == KNOWN.name


@pytest.mark.parametrize(
    "line",
    (
        "Koçun ekibi",
        "ZERRİN KOÇ",
        "zerrin.koc",
        "+90 532 201 45 67",
        "(0532) 201-45-67",
        "0532/201/45/67",
        "ZERRIN.KOC@EXAMPLE.COM",
    ),
)
def test_given_values_go_in_other_spellings(line: str) -> None:
    """Endings, capitals, the local part and phone separators."""
    content = separate(f"Developer\n{line} here\n{JOB}").content
    assert line not in content


def test_given_values_are_stored_as_given() -> None:
    """The record holds what was given, even when the CV lacks it."""
    record = separate(JOB).identity
    assert record.name == KNOWN.name
    assert KNOWN.email in record.emails
    assert KNOWN.phone in record.phones


def test_month_name_keeps_the_dates() -> None:
    """A candidate named May keeps the dates of the jobs."""
    content = separate(f"May Chen\n{JOB}", detect.Known("May Chen")).content
    assert "May 2019 - May 2021" in content
    assert "Chen" not in content


@pytest.mark.parametrize(
    "text, status",
    (
        ("Zerrin Kavaklı\nzerrin@example.com\n", "guessed"),
        ("Zerrin Kavaklı\nBackend Developer\n", "guessed"),
        ("Istanbul Turkey\nZerrin Kavaklı\nzk99@example.com\n", "uncertain"),
        ("Backend Developer\nSkills: Java\n", "uncertain"),
    ),
)
def test_status_without_a_given_name(text: str, status: str) -> None:
    """No name, or a name the e-mail does not bear out, is uncertain."""
    assert detect.separate(text).status == status


def test_status_with_a_given_name() -> None:
    """A given name makes the separation confirmed."""
    assert separate(JOB).status == "confirmed"


def test_leftover_is_found_by_a_second_method() -> None:
    """The check reports the kind of what is left, never the value."""
    left = detect.leftover("kept: ZERRIN and 532 201 45 67", KNOWN)
    assert left == {"name", "phone"}


def test_leftover_ignores_dates_and_longer_words() -> None:
    """A month in a date or a word that only starts like the name."""
    assert detect.leftover("May 2019, Mayfair", detect.Known("May")) == set()
    assert detect.leftover("Zerrinli Koçtaş 2019", KNOWN) == set()


def test_cv_with_a_value_left_is_refused(monkeypatch) -> None:
    """If a value survives the cuts, the CV does not go on."""
    monkeypatch.setattr(detect, "remove_known", lambda text, known: text)
    monkeypatch.setattr(detect, "remove_name_words", lambda text, *a: text)
    with pytest.raises(intake.IdentityLeftError) as refused:
        intake.prepare("Developer\nZerrin was here\n", KNOWN)
    assert "Zerrin" not in str(refused.value)


def test_given_phone_does_not_take_the_line_above() -> None:
    """A year that ends the line before the number stays.

    The given number has exactly the digits the check looks for, so a
    pattern that crossed a line break would take the year as a country code.
    """
    known = detect.Known("Zerrin Koç", phone="532 014 567")
    content = separate("Developer\nAcme, 2015 - 2019\n532 014 567\n", known)
    assert "2015 - 2019" in content.content
    assert "014 567" not in content.content


@pytest.mark.parametrize(
    "name, email",
    (("Bo Sample", "bo@example.com"), ("Li Wei", "li.w@example.com")),
)
def test_a_two_letter_name_bears_out(name: str, email: str) -> None:
    """A short name that is a whole part of the address is not doubted."""
    assert detect.separate(f"{name}\n{email}\n").status == "guessed"


@pytest.mark.parametrize(
    "given, written",
    (
        ("+45 12 34 56 78", "12 34 56 78"),
        ("+45 12345678", "+45 12345678"),
        ("+47 123 45 678", "12345678"),
        ("+90 0532 201 45 67", "0532 201 45 67"),
        ("+90 532 201 45 67", "(532) 201-45-67"),
        ("+1 212 555 0148", "212.555.0148"),
        ("+852 2345 6789", "2345-6789"),
    ),
)
def test_a_given_country_code_is_set_aside(given: str, written: str) -> None:
    """With or without its code the number goes, however short it is."""
    known = detect.Known("Zerrin Koç", phone=given)
    content = detect.separate(f"Developer\nCall {written} today\n", known)
    assert written not in content.content
    assert detect.leftover(f"Call {written}", known) == {"phone"}


@pytest.mark.parametrize(
    "head",
    (
        "Istanbul Turkey\nZerrin Kavaklı",
        "Open To Work\nZerrin Kavaklı",
        "Growth Wizard\nZerrin Kavaklı",
    ),
)
def test_several_names_and_no_email_is_uncertain(head: str) -> None:
    """Which line is the name cannot be told: a person must say."""
    assert (
        detect.separate(f"{head}\nBackend Developer\n").status == "uncertain"
    )


@pytest.mark.parametrize(
    "head",
    (
        "Zerrin Kavaklı\nBackend Developer",
        "Name: Zerrin Kavaklı\nIstanbul Turkey",
        "Istanbul Turkey\nZerrin Kavaklı\nzerrin.k@example.com",
    ),
)
def test_one_name_or_a_borne_out_one_is_guessed(head: str) -> None:
    """One candidate, a labeled name or an address that fits: not doubted."""
    assert detect.separate(f"{head}\nSkills: Java\n").status == "guessed"


@pytest.mark.parametrize(
    "line",
    (
        "References\nHans-Rainer Weiß, Director\n",
        "Manager: Karl-Heinz Müller\n",
        "Signed Jean-Luc O'Brien\n",
        "Reports to Mary-Jane Watson\n",
    ),
)
def test_a_hyphenated_name_of_another_goes(line: str) -> None:
    """A hyphen or an apostrophe inside a name does not hide it."""
    content = detect.separate(f"Zerrin Kavaklı\nDeveloper\n{line}").content
    for part in ("Rainer", "Heinz", "Brien", "Jane"):
        assert part not in content


@pytest.mark.parametrize(
    "name",
    ("Katharine van der Dussen", "Omar bin Salman", "Maria de la Cruz"),
)
def test_a_name_with_particles_of_another_goes(name: str) -> None:
    """Small words inside a surname do not hide a referee."""
    text = f"Zerrin Kavaklı\nDeveloper\nReferences\n{name}, Director\n"
    content = detect.separate(text).content
    assert name.split()[-1] not in content
