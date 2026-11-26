"""An address under its label, a short street word, short birth labels.

Found 2026-11-26 with made-up values: an address on the line below
"Adres", a street written with "Cd." and a birth date after "Doğ. Tar." or
"D.Tarihi" stayed in the content. The expectations were written before the
fix. Job lines, dates, a town alone and "CI/CD" must stay.
"""

import pytest

from src.identity import detect, scan

TOP = "Zerrin Kavaklı\nBackend Developer\n"
JOB = "Backend Developer, Acme Systems, 2019-present\n"


def content(lines: str) -> str:
    """The content of a CV that holds the lines under the header."""
    return detect.separate(f"{TOP}{lines}\n{JOB}").content


@pytest.mark.parametrize(
    "lines, gone",
    (
        ("Adres\nMoore Caddesi 12 Kadıköy", "Moore"),
        ("Adres:\nGül Apartmanı 4, Kadıköy", "Gül"),
        ("Address\n12 Elm Road, Austin", "Elm"),
        ("ADDRESS:\n\n44 Harbor Way", "Harbor"),
        ("Atatürk Cd. 14/3 Ankara", "Atatürk"),
        ("Gül Sk. 5 Kadıköy", "Gül"),
        ("Doğ. Tar.: 14.03.1990", "14.03.1990"),
        ("Doğ.Tar. 14/03/1990", "14/03/1990"),
        ("D.Tarihi: 14.03.1990", "14.03.1990"),
        ("D. Tarihi 14 Mart 1990", "1990"),
    ),
)
def test_value_is_cut(lines: str, gone: str) -> None:
    """The street or the birth date goes."""
    assert gone not in content(lines)
    assert JOB in content(lines)


@pytest.mark.parametrize(
    "lines",
    (
        "Adres\nKadıköy, İstanbul",
        "Address\nAvailable on request",
        "Address\nBackend Developer, Acme Systems, 2015 - 2019",
        "Skills: CI/CD 24/7 on call",
        "Set up CI/CD. 3 pipelines a week",
        "Email address validation\nBuilt 12 services",
        "Sürüm 2 sk. 3 testi",
    ),
)
def test_other_lines_stay(lines: str) -> None:
    """A town, a note, a job, a pipeline or a sentence is left alone."""
    assert lines in content(lines)


@pytest.mark.parametrize(
    "text",
    ("Adres\nMoore Caddesi 12", "Atatürk Cd. 14/3", "D.Tarihi: 14.03.1990"),
)
def test_scan_sees_the_same(text: str) -> None:
    """The scan before a request leaves finds what the separation cuts."""
    assert scan.scan(text) & {scan.KIND_ADDRESS, scan.KIND_BIRTH}


@pytest.mark.parametrize("label", ("Adres:  ", "Address:\t", "Adres  "))
def test_label_with_trailing_space(label: str) -> None:
    """The OCR model leaves spaces at a line's end: the address below goes."""
    found = content(f"{label}\nMoore Caddesi 12 Kadıköy  ")
    assert "Moore" not in found
    assert f"{label}\n" in found
