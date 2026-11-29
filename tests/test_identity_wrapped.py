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


@pytest.mark.parametrize("at", ["em|ma-roe", "emma-r|oe", "emma-|roe"])
def test_the_rest_of_a_broken_link_goes(at: str) -> None:
    got = content("linkedin.com/in/" + at.replace("|", "\n"))
    assert "roe\n" not in got and "ma-" not in got and "\noe" not in got


@pytest.mark.parametrize(
    "lines",
    [
        "linkedin.com/in/emma\nSKILLS",
        "linkedin.com/in/emma\n\npython",
        "linkedin.com/in/emma\nexcel and sql",
        "example.com\npython",
    ],
)
def test_what_is_no_link_tail_stays(lines: str) -> None:
    assert lines.split("\n")[-1] in content(lines)


# A street's name on lines above the one the address is recognised on.
HEADED = {
    "name, then kind": "Mimar Sinan\nCaddesi No: 41,\nAlsancak, Izmir",
    "kind on the line above": "Atatürk Caddesi\nNo: 112 Daire 5,\nIzmir",
    "over three lines": "Cumhuriyet\nMahallesi 1456\nSokak No: 8, Konak",
    "number under the street": "Fethi Bey Caddesi\nNo: 55 Kat: 3,\nIzmir",
    "flat number below": "Gazi Mah. Lale Sok. No: 3 D:\n9, Bursa",
    "apartment number below": "221 Linden Avenue, Apt.\n14, Ankara",
}
STREET_PARTS = ("Mimar", "Sinan", "Atatürk", "Cumhuriyet", "1456", "Fethi")
STREET_PARTS += ("Caddesi", "Mahallesi", "9,", "14,")


@pytest.mark.parametrize("name", HEADED)
def test_the_start_of_an_address_goes(name: str) -> None:
    got = content("CONTACT\n" + HEADED[name])
    assert not [v for v in STREET_PARTS if v in got], got
    assert "CONTACT" in got and "Analyst, 2019 - 2021" in got


BEFORE = {
    "a heading": "EXPERIENCE",
    "a job with its dates": "Cadde Store, Assistant 2016 - 2018",
    "a bullet": "- Ran the Sokak Festival stand",
    "a long line": "I ran the office of the Daire for a year",
    "a skill": "Reporting",
}


@pytest.mark.parametrize("name", BEFORE)
def test_what_stands_above_an_address_stays(name: str) -> None:
    got = content(f"{BEFORE[name]}\nAtatürk Caddesi No: 112 Daire 5")
    assert BEFORE[name] in got and "112" not in got, got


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
