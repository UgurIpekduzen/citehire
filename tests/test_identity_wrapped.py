"""An address or an e-mail address broken over lines is still cut.

A narrow column breaks lines in the middle of a value; every recogniser
looked at one line at a time, so the value stayed in the content (found on
2026-11-28 on a page read column by column). Every value here is made up.
"""

import pytest

from src.identity import detect

TAIL = "\nEXPERIENCE\nAnalyst, 2019 - 2021\n- Built 3 reports a week\n"


def content(head: str) -> str:
    return detect.separate("Jane Roe\n" + head + TAIL).content


ADDRESSES = {
    "after a comma, labelled": "Lab Address: 74 Kendall Square,\n"
    "Cambridge, MA 02139",
    "after a comma, no label": "74 Kendall Square,\nCambridge, MA 02139",
    "inside the street name": "Address: 18 Willow Creek\nRoad, Leeds LS6 2AB",
    "inside the street": "18 Willow Creek\nRoad, Leeds LS6 2AB",
    "German, number apart": "Anschrift: Lindenstraße\n14, 10115 Berlin",
    "over three lines": "74 Kendall\nSquare, Cambridge,\nMA 02139",
    "spaces at the line ends": "74 Kendall Square,  \nCambridge, MA 02139  ",
}
VALUES = ("Kendall", "Willow", "Linden", "02139", "LS6", "10115", "Leeds")


@pytest.mark.parametrize("name", ADDRESSES)
def test_a_broken_address_is_cut(name: str) -> None:
    got = content(ADDRESSES[name])
    assert not [v for v in VALUES if v in got], got
    assert detect.ADDRESS in got and "Analyst, 2019 - 2021" in got


E_MAILS = {
    "before the at sign": "jane.roe.research\n@example.com",
    "after the at sign": "jane.roe@\nexample.com",
    "inside the domain": "jane.roe@exam\nple.com",
}


@pytest.mark.parametrize("name", E_MAILS)
def test_a_broken_e_mail_address_is_cut(name: str) -> None:
    result = detect.separate("Jane Roe\n" + E_MAILS[name] + TAIL)
    assert not [v for v in ("jane", "exam", "ple.com") if v in result.content]
    assert any("@" in e for e in result.identity.emails)


KEPT = {
    "two jobs": "Support Lead, Harbor Group\nBuilt 40 reports, Berlin office",
    "figures and places": "Managed 12 sites,\nIstanbul and Ankara",
    "a count and a year": "Trained 120 people,\nAnkara 2019",
    "an amount": "Raised sales by 14,\nUSD 25000 a quarter",
    "a word before an address": "Contact\njane.roe@example.com",
}


@pytest.mark.parametrize("name", KEPT)
def test_lines_of_work_stay(name: str) -> None:
    got = content(KEPT[name])
    for line in KEPT[name].splitlines():
        if "@" not in line:
            assert line in got, got


@pytest.mark.parametrize("heading", ["Kontakt", "Angaben", "Teamarbeit."])
def test_the_line_above_an_address_stays(heading: str) -> None:
    got = content(f"{heading}\nLindenstraße\n14, 10115 Berlin")
    assert heading in got and "10115" not in got


def test_a_date_beside_a_broken_address_stays() -> None:
    got = content("74 Kendall Square,\nCambridge, MA 02139\n2018 - 2019")
    assert "2018 - 2019" in got


# The first line is cut by a rule for one line; what follows must go too.
CONTINUED = {
    "label, comma": "Adres: Papatya Sokak No: 14,\nDaire 6, Kadıköy, İstanbul",
    "label, number apart": "İkamet: Liman Yolu Caddesi No:\n"
    "41, Daire 3, Mersin",
    "three lines": "Adres: Menekşe Mahallesi,\nHasat Sokak No: 21,\n"
    "Seferihisar, İzmir",
    "town and code apart": "4 Fable Court, Brackenford,\nLondon W8 2QX",
    "town cut in two": "26 Wattleglass Street, Fenwick\nBay, NSW 2046",
    "postcode cut in two": "7 Quarry Road, Inverness IV2\n7PL",
    "waits for a flat number": "Adres: Gül Sokak No: 26, Daire\n"
    "2, Karşıyaka, İzmir",
    "town after the code": "Adresse: Hafenweg 27, 48155\nMünster",
    "only a number after the label": "Address: 3018\nSouth Harper\n"
    "Avenue, Chicago,\nIL 60616",
    "street type on the next line": "Address: 7 Orchard\n"
    "Steps, Lanton, LT\n44201",
}
# "2046" stays on one line too: a postcode that reads as a year is kept as a
# date, a limit of the rules whatever the lines.
PARTS = ("Daire", "Mersin", "İzmir", "Seferihisar", "W8", "Bay")
PARTS += ("7PL", "Karşıyaka", "48155", "Münster")
PARTS += ("Harper", "60616", "Steps", "44201")


@pytest.mark.parametrize("name", CONTINUED)
def test_the_rest_of_an_address_goes(name: str) -> None:
    got = content(CONTINUED[name])
    assert not [v for v in PARTS if v in got], got
    assert "Analyst, 2019 - 2021" in got


AFTER = {
    "a heading": "Address: 12 Elm Road, Leeds\nPROFILE",
    "a skill line": "74 Kendall Square, Cambridge, MA 02139\n"
    "Python, SQL, reporting",
    "a job under it": "Adres: Papatya Sokak No: 14,\n"
    "Analyst, Harbor Group, 2019 - 2021",
    "a long sentence": "Address: 12 Elm Road, Leeds,\n"
    "I build reporting tools for warehouse teams every day",
}


@pytest.mark.parametrize("name", AFTER)
def test_what_follows_an_address_stays(name: str) -> None:
    assert AFTER[name].splitlines()[1] in content(AFTER[name])
