"""Gaps the first set written by another model found (2026-11-27).

A given name stayed inside a personal web address, street addresses of
other countries and rarer street words stayed, and a slogan at the top was
read as the name. The values here are other made-up ones, and the lines
that must stay are checked with them.
"""

import pytest

from src.identity import detect

NAME = "Zerrin Kavaklı"
TOP = f"{NAME}\nzerrin.kavakli@example.com\n"


def given(lines: str) -> str:
    """The content of a CV whose name was typed."""
    return detect.separate(TOP + lines, detect.Known(NAME)).content


@pytest.mark.parametrize(
    "address",
    (
        "zerrinkavakli.example.org",
        "kavaklizerrin.example.net",
        "ZerrinKavakli",
        "zkavakli.example.dev",
        "https://example.dev/~zerrin_kavakli",
        "zerrinkavaklı.example.org/work",
    ),
)
def test_a_name_run_together_in_an_address(address: str) -> None:
    found = given(f"Selected work: {address}\n")
    assert "kavakl" not in detect.fold(found)


@pytest.mark.parametrize(
    "address", ("zerrinkavakli.example.org", "KavakliZerrin")
)
def test_the_second_check_sees_a_joined_name(address: str) -> None:
    assert "name" in detect.leftover(f"Work: {address}", detect.Known(NAME))


@pytest.mark.parametrize(
    "line",
    ("Kavaklıdere office, 2019 - 2021", "Zerrinoglu Ltd, 2016 - 2018"),
)
def test_a_longer_word_with_one_name_part_stays(line: str) -> None:
    assert (
        line
        in detect.separate(
            f"Ayla Tunç\n{line}\n", detect.Known("Ayla Tunç")
        ).content
    )


@pytest.mark.parametrize(
    "address",
    (
        "Ahornweg 3, 50667 Köln",
        "Goethestraße 27, 60313 Frankfurt",
        "Neue Gasse 4, 90402 Nürnberg",
        "Hafenallee 12a",
        "Täschnerplatz 7/1",
        "5 Rue de la Paix, Nantes 44000, France",
        "21 Willow Row, Eastford, EF 30412",
        "8 Cobble Yard, Perth WA 6000",
        "40 Heron Walk, Milford, MF 2QT",
        "12 Larch Mews",
    ),
)
@pytest.mark.parametrize("label", ("", "Home: "))
def test_a_street_address(address: str, label: str) -> None:
    found = given(f"{label}{address}\n")
    assert address not in found and detect.ADDRESS in found


@pytest.mark.parametrize(
    "line",
    (
        "Managed 12 Stores, Budget 50000 euros a year",
        "Led 5 Teams across 3 sites, Revenue USD 25000",
        "3 Years Run, 2019 - 2022",
        "Certified to ISO 9001 in 2020",
        "Monitoring 5 services, 2019",
        "Engineering Lead, Northwind, 2018 - present",
        "Shipped 14 releases on the Platform 3 rewrite",
        "Python 3, PostgreSQL 15, Kafka",
    ),
)
def test_a_line_of_work_is_not_an_address(line: str) -> None:
    assert line in given(f"{line}\n")


@pytest.mark.parametrize(
    "slogan", ("WHY ZERRIN", "A NOTE FROM ZERRIN", "Meet Your Analyst")
)
def test_a_slogan_is_not_the_name(slogan: str) -> None:
    text = f"{slogan}\n{NAME}\nzerrin.kavakli@example.com\n"
    result = detect.separate(text)
    assert result.identity.name == NAME
    assert "Kavaklı" not in result.content
