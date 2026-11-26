"""Phone cuts keep the dates around them, and dates are kept as written.

The phone pattern crossed a line break and took the year at the end of the
line above, took a year written after a number with it, and missed numbers
split by a slash or a long dash (found 2026-11-27). The ways of writing a
date below are tried beside every kind of cut. The expectations were written
before the fix. Every value is made up.
"""

import pytest

from src.identity import detect, scan

TOP = "Zerrin Kavaklı\n"
PHONE = "0532 201 45 67"


def content(lines: str) -> str:
    """The content of a CV with the lines under the name."""
    return detect.separate(f"{TOP}{lines}\n").content


@pytest.mark.parametrize(
    "lines, kept",
    (
        (f"{PHONE} 2019", "2019"),
        (f"{PHONE} 2019 - 2021", "2019 - 2021"),
        (f"2018 {PHONE}", "2018"),
        (f"Since 2019\n{PHONE}", "Since 2019\n"),
        (f"Acme, 2015 - 2019\n{PHONE}", "2015 - 2019\n"),
        (f"{PHONE}\n2019 - 2021 at Acme", "2019 - 2021 at Acme"),
        ("Managed 4500 users\n532 201 45 67", "Managed 4500 users\n"),
    ),
)
def test_a_phone_cut_keeps_what_is_around(lines: str, kept: str) -> None:
    """The number goes; the year or line beside it stays."""
    result = content(lines)
    assert kept in result
    assert "201 45 67" not in result


@pytest.mark.parametrize(
    "number",
    (
        "0532/201/45/67",
        "0170/1234567",
        "0532–201–45–67",
        "+90 532—201—45—67",
        "+90 532 201 2019",
        "(0532) 201 4567",
    ),
)
def test_a_number_goes_however_split(number: str) -> None:
    """A slash or a long dash does not hide a number from cut or scan."""
    assert number not in content(f"Tel: {number}")
    assert scan.KIND_PHONE in scan.scan(f"Tel: {number}")


@pytest.mark.parametrize(
    "line",
    (
        "Server 192.168.100.200",
        "Latency fell from 10.0.0.1 to 10.0.0.255",
    ),
)
def test_an_address_of_a_machine_is_no_phone(line: str) -> None:
    """Four dotted numbers up to 255 are not a phone."""
    assert line in content(line)
    assert scan.KIND_PHONE not in scan.scan(line)


# The ways a CV writes when a job or a study was.
DATES = (
    "May 2019 - May 2021",
    "Sept. 2019 – Present",
    "2019 – 2021",
    "2019—2021",
    "2019-günümüz",
    "2019 - halen",
    "2019 - devam ediyor",
    "2019 - current",
    "2019 to 2021",
    "03/2013 - 09.2014",
    "12/2019 - 01/2020",
    "2019.03 - 2020.05",
    "2019-03 – 2020-05",
    "03.19 - 05.21",
    "June '19 - Aug '21",
    "'19–'21",
    "2019/20",
    "Q3 2020 - Q1 2022",
    "Yaz 2019",
    "Summer 2018",
    "Since 2019",
    "2019'dan beri",
    "2019 yılından itibaren",
    "1 March 2019 - 5 May 2020",
    "01.03.2019 - 05.05.2020",
    "Eylül 2019 - Ocak 2020",
)
CONTEXTS = (
    "Backend Developer, Acme, {d}",
    "{d}\n" + PHONE,
    PHONE + " | {d}",
    PHONE + " {d}",
    "Gül Mahallesi Lale Sokak {d}",
    "Mentor: Murat Aksoy {d}",
    "References\nMurat Aksoy, {d}",
    "Signed Murat Aksoy {d}",
)


@pytest.mark.parametrize("date", DATES)
def test_a_date_stays_as_written(date: str) -> None:
    """Beside a phone, an address or a person, the date is still there."""
    lost = [c for c in CONTEXTS if date not in content(c.format(d=date))]
    assert lost == []


@pytest.mark.parametrize("split", ("0532 201\n45 67", "755 407\n5418 22"))
def test_a_number_broken_over_two_lines_goes(split: str) -> None:
    """A line the OCR model broke inside a number does not hide it."""
    assert split.split("\n")[0] not in content(split)


def test_a_number_above_is_not_taken_with_the_phone() -> None:
    """A figure at the end of a line stays when the phone starts the next."""
    result = content(f"Latency fell to 4500\n{PHONE}")
    assert "4500" in result and "201 45 67" not in result
