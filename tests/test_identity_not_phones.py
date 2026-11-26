"""What the experience count reads stays; some long numbers are no phones.

The count of years (`experience.years_shown`) reads date spans and stated
figures ("5 years"); a cut that takes one changes what a candidate is
credited with. Separately, an IBAN, an ISBN and a list of scores were cut
as phone numbers (found 2026-11-27). A number is set aside only when it is
shown to be something else: a number that merely could be a phone is still
cut, since a leak is worse than a lost figure. The expectations were
written before the fix.
"""

from datetime import date

import pytest

from src.identity import detect, scan
from src.knowledge import experience

TODAY = date(2026, 11, 27)
EXPRESSIONS = (
    "Jan 2020 - Dec 2021",
    "from 2017 until 2020",
    "2019 ile 2021",
    "2019 to 2021",
    "2019 - present",
    "2019-günümüz",
    "2019 - current",
    "June 2021 - now",
    "2019 - today",
    "5 years",
    "7+ yrs",
    "3 yıl",
    "2.5 years",
)
LINES = (
    "Acme, {d}",
    "Moda Mahallesi Bahariye Sokak {d}",
    "Mentor: Deniz Arslan {d}",
    "References\nDeniz Arslan, {d}",
    "0507 884 12 09 {d}",
    "{d}\n0507 884 12 09",
)


def content(lines: str) -> str:
    """The content of a CV with the lines under the name."""
    return detect.separate(f"Zerrin Kavaklı\n{lines}\n").content


@pytest.mark.parametrize("expression", EXPRESSIONS)
def test_the_years_counted_do_not_change(expression: str) -> None:
    """Whatever stands beside it, the CV shows the same years."""
    changed = []
    for line in LINES:
        text = "Zerrin Kavaklı\n" + line.format(d=expression) + "\n"
        before = experience.years_shown(text, TODAY)
        after = experience.years_shown(detect.separate(text).content, TODAY)
        if before != after:
            changed.append(line)
    assert changed == []


def test_an_iban_goes_as_an_identity_number() -> None:
    """A valid IBAN is identity: cut whole and counted as such."""
    result = detect.separate("Z K\nIBAN TR33 0006 1005 1978 6457 8413 26\n")
    assert "6457" not in result.content and "TR33" not in result.content
    assert detect.ID_NUMBER in result.content
    assert detect.PHONE not in result.content
    assert scan.KIND_ID in scan.scan("TR330006100519786457841326")


@pytest.mark.parametrize(
    "line",
    (
        "ISBN 978-3-16-148410-0",
        "My book, 9783161484100, sold well",
        "Scores 90 85 77 92 88 81",
        "Marks: 45 60 75 80 95",
    ),
)
def test_a_shown_other_number_stays(line: str) -> None:
    """An ISBN with a right check digit and a list of scores are kept."""
    assert line in content(line)
    assert scan.KIND_PHONE not in scan.scan(line)


@pytest.mark.parametrize(
    "number",
    (
        "978-3-16-148410-5",
        "+978 3 16 148410 0",
        "05 32 20 14 56 7",
        "01 23 45 67 89",
        "+33 1 23 45 67 89",
        "53 22 01 45 678",
        "4500123987",
    ),
)
def test_a_number_that_could_be_a_phone_goes(number: str) -> None:
    """A wrong check digit, a "+", a leading zero or no sign: still cut."""
    assert number not in content(f"Contact {number}")
