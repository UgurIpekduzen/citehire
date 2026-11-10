import unicodedata

import pytest

from eval import golden, identity_cases
from src.identity import detect

PER_TEMPLATE = 50


@pytest.mark.parametrize("template", list(identity_cases.TEMPLATES))
def test_no_generated_identity_value_stays_in_the_content(
    template: str,
) -> None:
    for i in range(PER_TEMPLATE):
        case = identity_cases.make_case(template, identity_cases.SEED + i)
        result = detect.separate(case.text)
        assert identity_cases.remaining(result.content, case) == []
        assert identity_cases.kept(result.content, case)


@pytest.mark.parametrize("template", list(identity_cases.TEMPLATES))
def test_the_record_holds_what_was_removed(template: str) -> None:
    case = identity_cases.make_case(template, identity_cases.SEED)
    record = detect.separate(case.text).identity
    # The record keeps the name as written (a header may be in capitals).
    assert record.name.lower() == case.name.lower()
    assert case.email in record.emails
    if "{link}" in identity_cases.TEMPLATES[template]:
        assert case.link in record.links


def test_cvs_without_identity_come_back_unchanged() -> None:
    texts = [
        candidate.cv_text
        for example in golden.load()
        if example.kind == "ranking"
        for candidate in example.candidates
    ]
    assert len(texts) >= 40
    for text in texts:
        result = detect.separate(text)
        assert result.content == text
        assert result.identity == detect.IdentityRecord()


@pytest.mark.parametrize(
    "line",
    [
        "Senior Data Engineer",
        "Backend Developer",
        "Software Engineer II",
        "SUMMARY",
        "Curriculum Vitae",
        "Python and Django",
    ],
)
def test_headings_and_job_titles_are_not_names(line: str) -> None:
    assert not detect.looks_like_name(line)


@pytest.mark.parametrize(
    "text",
    [
        "Worked there 2019 - 2023 and left.",
        "Employed 2015-2018, 2019-2023.",
        "Ran Python 3.12.1 in production.",
        "Served 1,000,000 users and 12-15 teams.",
        "Passed ISO 27001:2013 audits.",
    ],
)
def test_dates_versions_and_counts_are_not_phone_numbers(text: str) -> None:
    assert detect.separate(text).content == text


def test_a_name_word_inside_another_word_stays() -> None:
    text = "Mia Carter\nmia@example.com\n\nMia worked in Miami."
    assert "Miami" in detect.separate(text).content


def test_an_accent_written_as_two_characters_is_matched() -> None:
    name = unicodedata.normalize("NFD", "José Álvarez")
    result = detect.separate(f"{name}\nBuilt services. {name} led it.")
    assert "Alvarez" not in result.content and "Jose" not in result.content
    assert "Álvarez" not in result.content


def test_a_surname_particle_does_not_stop_the_name() -> None:
    result = detect.separate("Anna van der Berg\nBuilt services in Python.")
    assert result.identity.name == "Anna van der Berg"
    assert "Berg" not in result.content


def test_the_record_does_not_print_its_values() -> None:
    record = detect.IdentityRecord(
        name="Mia Carter", emails=("mia@example.com",)
    )
    assert "Mia" not in repr(record) and "example.com" not in repr(record)


# The limits below are stated in the module docstring. These tests keep
# them true: when one is closed, the test is changed with the docstring.


def test_a_name_that_is_not_at_the_top_is_not_found() -> None:
    text = "Experienced developer.\nBuilt many services.\n\n" * 4 + (
        "Reference: Mia Carter"
    )
    assert detect.separate(text).identity.name is None


def test_a_street_address_is_not_removed() -> None:
    text = "Mia Carter\n12 Baker Street, London\nBuilt services."
    assert "Baker Street" in detect.separate(text).content
