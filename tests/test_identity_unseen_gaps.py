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


@pytest.mark.parametrize(
    "line",
    (
        "Home: 12 Spruce Bend, Port Alder, ON K7L 4B2",
        "Address: 90 Elm Hollow, Fairview, T5J2R7",
        "Living at 31 Juniper Close, Stone Harbor, OR 97201. I enjoy it.",
        "I am based at 7 Birch Way Lane, Lakeside, EF 4QT and travel.",
        "Reach me at 3 Quay Steps, Dunmore, NSW 2550 any weekday.",
    ),
)
def test_an_address_inside_a_line(line: str) -> None:
    """With a postcode that cannot be taken for another number."""
    found = given(f"{line}\n")
    assert detect.ADDRESS in found
    street = line.split(",")[0].split()[-1]
    assert f"{street}," not in found


@pytest.mark.parametrize(
    "line",
    (
        "Closed 3 Day Close, Month End, 12 teams",
        "Ran 5 Sites, North Region, USD 40000 a year",
        "Moved 2 Plants, East Zone, ISO 14001 certified",
    ),
)
def test_figures_in_a_sentence_are_no_address(line: str) -> None:
    assert line in given(f"{line}\n")


@pytest.mark.parametrize(
    "phone", ("0221 / 480 33 12", "030 / 9012-3456", "0151/ 2345 6789")
)
def test_a_number_parted_by_a_spaced_slash(phone: str) -> None:
    result = detect.separate(f"{TOP}Tel. {phone}\n")
    assert phone not in result.content and detect.PHONE in result.content


@pytest.mark.parametrize(
    "line",
    ("Scores 012 / 480 points", "Rooms 0101 / 0102", "Ratio 100 / 25000"),
)
def test_a_pair_of_figures_is_no_number(line: str) -> None:
    assert line in detect.separate(f"{TOP}{line}\n").content


@pytest.mark.parametrize(
    "phone",
    ("+1 555-019-2044", "+90 532 123 2021", "(0212) 555-1999"),
)
@pytest.mark.parametrize(
    "under",
    ("18 Larch Row, Eastford, EF 30412", "12 things I built", "2019 - 2021"),
)
def test_a_year_like_end_above_digits(phone: str, under: str) -> None:
    """The number goes and the line under it is judged by itself."""
    result = detect.separate(f"{TOP}{phone}\n{under}\nBackend work\n")
    assert phone not in result.content and detect.PHONE in result.content


@pytest.mark.parametrize(
    "address",
    (
        "15 Cedar Bend, Northfjord, 5003",
        "7 Quarry Bank, 4450 Lindvik",
        "22 Harbour Steps, Mellby, 114 55",
        "3 Old Mill, Zielona, 00-950",
        "9 Tulip Dyke, Veenhaven, 1017 AB",
        "40 Temple Marg, Rampur, 560001",
        "5 Ponte Velha, Aldeia, 1250-096",
    ),
)
@pytest.mark.parametrize("label", ("", "Address: ", "Home: "))
def test_a_whole_line_with_a_postcode(address: str, label: str) -> None:
    found = detect.separate(f"{TOP}{label}{address}\n").content
    assert address not in found and detect.ADDRESS in found


@pytest.mark.parametrize(
    "line",
    (
        "12 Sales Awards, Istanbul, 2019",
        "3 Open Days, North Campus, 2021",
        "- 5 Sites, North Region, 4500 users",
        "40 Servers, Two Regions, 99.95 uptime",
        "2 Releases, Payments, version 1017",
    ),
)
def test_a_line_of_figures_stays(line: str) -> None:
    found = detect.separate(f"{TOP}Backend work\n{line}\n").content
    assert line in found
