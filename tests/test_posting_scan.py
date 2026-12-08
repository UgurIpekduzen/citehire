"""Tests of the identity scan of a job posting, with made-up names."""

import pytest

from src.identity import posting_scan, scan


@pytest.mark.parametrize(
    "text",
    [
        "## Preferred Qualifications\n- Python",
        "## Role Overview\nWe build data products.",
        "### Developing AI Solutions\n- Contact Center Management",
        "Data Platform Engineer\nOur team lead sets the priorities.",
        "İletişim becerisi ve takım liderliği aranır.",
    ],
)
def test_headings_and_work_words_are_no_person(text: str) -> None:
    """Titles, section names and fields of work do not stop a posting."""
    assert posting_scan.scan_posting(text) == set()


@pytest.mark.parametrize(
    "text",
    [
        "Contact: Mira Quill",
        "Our team lead is Mira Quill.",
        "Ekip liderimiz Mira Quill’dir.",
        "Başvuruları işe alım sorumlumuz Mira Quill değerlendiriyor.",
        "Questions? Reach out to Mira Quill",
        "Best regards,\nMira Quill",
        "Mira Quill, Talent Partner",
        "Send your CV to Mira Quill.",
        "**Contact:** Mira Quill",
        "Mira Quill ile iletişime geçin.",
        "CV'nizi Mira Quill'e gönderin.",
        "İK: Mira Quill",
        "Jennifer Quill will read your application.",
    ],
)
def test_a_named_person_stops_a_posting(text: str) -> None:
    """A name after a cue, before a role or from the lists is found."""
    assert scan.KIND_NAME in posting_scan.scan_posting(text)


def test_contacts_are_still_found() -> None:
    """The other checks of the CV scan run on a posting too."""
    text = "Apply at jane.roe@example.com or +90 532 000 11 22"
    kinds = posting_scan.scan_posting(text)
    assert {scan.KIND_EMAIL, scan.KIND_PHONE} <= kinds


@pytest.mark.parametrize(
    "line",
    [
        "ayse.kocaturk\u200b@\u200bexample.com",
        "ayse.kocaturk\uff20example.com",
        "ayse.kocaturk@\nexample.com",
        "Con\u200btact: Ayse Kocaturk",
    ],
)
def test_a_disguised_contact_stops_a_posting(line: str) -> None:
    """Unseen characters, other widths and a break at the sign."""
    assert posting_scan.scan_posting(f"We need Python.\n{line}\n")


def test_a_very_long_word_keeps_its_two_ends() -> None:
    """The pattern of an address takes the square of a word's length."""
    flat = posting_scan.flattened("a." * 10_000 + "me@example.com")
    assert len(flat) < 300 and flat.endswith("me@example.com")
