"""Where a part of a CV ends, and what counts as an address or a Turkish CV.

Found 2026-11-26 by attacking the fixes of that day: after a references
heading, a section with an unknown heading lost its skills as people; a
referee written "Firm - Name" stayed; any line with a digit under "Address"
was cut; one Turkish place name made an English CV read Turkish endings.
The expectations were written before the change. Every value is made up.
"""

import pytest

from src import sections
from src.identity import detect
from src.knowledge import cv_structure

TOP = "Zerrin Kavaklı\nBackend Developer\n"


def content(lines: str) -> str:
    """The content of a CV with the lines under the header."""
    return detect.separate(TOP + lines).content


@pytest.mark.parametrize(
    "after",
    (
        "TECHNICAL STACK\nApache Kafka, Apache Spark\nGoogle Cloud\n",
        "Teknik Yetkinlikler\nMicrosoft Excel, Power Query\n",
        "Selected Publications\nStream Processing, Revisited\n",
        "Apache Kafka, Apache Spark\n",
    ),
)
def test_lines_after_the_referees_stay(after: str) -> None:
    """Past a blank line, only a line that reads as a referee is one."""
    found = content(f"References\nHakan Tunç, CTO\n\n{after}")
    assert "Hakan" not in found
    assert after in found


@pytest.mark.parametrize(
    "second",
    (
        "Ina Falk, Team Lead\n",
        "Ina Falk\nEngineering Manager\n",
        "Ina Falk\nina.falk@example.com\n",
        "Ina Falk - Bright Labs\n",
    ),
)
def test_a_second_referee_after_a_blank_line(second: str) -> None:
    """A name with a title, a firm or a contact is still a referee."""
    found = content(f"References\nTom Berg, CTO\n\n{second}")
    assert "Falk" not in found and "Berg" not in found


@pytest.mark.parametrize(
    "line",
    (
        "Acme Systems - Hakan Tunç",
        "Bright Labs | Hakan Tunç",
        "Delta University, Hakan Tunç",
    ),
)
def test_a_referee_after_the_firm(line: str) -> None:
    """The person goes and the firm stays when the firm comes first."""
    found = content(f"References\n{line}\n")
    assert "Hakan" not in found
    assert line.split(" ")[0] in found


@pytest.mark.parametrize(
    "line",
    ("3 production services in Java 17", "12 years of consulting", "Room 4"),
)
def test_a_digit_is_not_an_address(line: str) -> None:
    """Under "Address" a line needs more than a number to be one."""
    assert line in content(f"Address\n{line}\n")


@pytest.mark.parametrize(
    "line",
    ("44 Harbor Way", "Gül Apartmanı 4, Kadıköy", "Lale 5/3", "34710 Moda"),
)
def test_an_address_under_its_label_still_goes(line: str) -> None:
    """A house before a street name, a street word, a flat or a code."""
    assert line not in content(f"Address\n{line}\n")


def test_one_turkish_place_does_not_turn_on_endings() -> None:
    """An English CV that names İzmir keeps "Martin"."""
    text = (
        "John Mart\nDeveloper\nİzmir branch\n"
        "Worked with Martin Fowler's patterns\n"
    )
    assert "Martin Fowler's patterns" in detect.separate(text).content


def test_a_turkish_cv_still_reads_endings() -> None:
    """A CV written in Turkish takes endings with a plain name."""
    text = (
        "Mert Demir\nYazılım geliştirici\nBeş yıl çalıştı, ekip yönetti\n"
        "Demirden gelen öneri uygulandı\n"
    )
    assert "Demirden" not in detect.separate(text).content


def test_both_readers_use_one_table_of_headings() -> None:
    """The structure of a CV and the separation know the same headings."""
    assert cv_structure.heading_kind is sections.heading_kind
    for heading in ("Work Experience", "İş Deneyimi", "Teknik Yetkinlikler"):
        assert sections.heading_kind(heading) is not None


@pytest.mark.parametrize(
    "tail", ("Sedef Uçar\n", "Sedef Uçar\n\nHobbies\nChess\n")
)
def test_a_lone_name_after_a_blank_line(tail: str) -> None:
    """A name alone with nothing under it is a referee, not a heading."""
    assert "Sedef" not in content(f"References\nOrhan Baş, CTO\n\n{tail}")


@pytest.mark.parametrize(
    "line",
    (
        "Northwind Traders - Sedef Uçar",
        "Sedef Uçar, Northwind Traders",
        "Blue Harbor | Sedef Uçar",
    ),
)
def test_a_firm_no_word_marks_beside_a_name(line: str) -> None:
    """Where the person cannot be told from the firm, both go."""
    assert "Sedef" not in content(f"References\n{line}\n")


@pytest.mark.parametrize(
    "heading", ("CORE COMPETENCIES", "ÇALIŞMA ALANLARI", "TOOLBOX")
)
def test_a_heading_in_capitals_closes_the_block(heading: str) -> None:
    """A list under a heading no table knows is kept, blank line or not."""
    skills = "Risk Analysis, Cash Flow\nPower Query, Visual Studio\n"
    found = content(f"References\nOrhan Baş, CTO\n{heading}\n{skills}")
    assert heading in found and skills in found
    assert "Orhan" not in found


def test_referees_written_in_capitals_still_go() -> None:
    """Capitals alone are no heading when the whole block is in capitals."""
    found = content("REFERENCES\nORHAN BAŞ, CTO\nSEDEF UÇAR\n")
    assert "ORHAN" not in found and "SEDEF" not in found


@pytest.mark.parametrize("line", ("Yeni Mahalle 22", "Gül Cadde 4"))
def test_a_short_street_word_under_its_label(line: str) -> None:
    """ "Mahalle" and "Cadde" are written as often as the longer forms."""
    assert line not in content(f"İkametgah:\n{line}\n")


def test_one_street_word_alone_is_no_address() -> None:
    """A line of work that says "cadde" is left."""
    line = "Cadde mağazalarında satış ekibini yönetti"
    assert line in content(f"{line}\n")


@pytest.mark.parametrize("word", ("Selinden", "Selinle"))
def test_a_guessed_name_with_a_turkish_letter(word: str) -> None:
    """The endings go as they do when the same name is typed.

    The CV is in English, with one Turkish sentence. A word of three
    letters ("Koç") takes no ending when guessed: a written limit.
    """
    text = f"Selin Koç\nSystems Analyst\n{word} çalışıldı\n"
    assert word not in detect.separate(text).content


@pytest.mark.parametrize(
    "line",
    (
        "Doğ. Tar : 02.11.1988",
        "Doğ Tar 02.11.1988",
        "D. Tar: 02.11.1988",
    ),
)
def test_the_birth_word_without_its_dot(line: str) -> None:
    """The short form of the word, with or without dot and colon."""
    assert "1988" not in content(f"{line}\n")
