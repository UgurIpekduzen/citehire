"""A date of a job or a study is never cut, whatever rule asks for it.

Experience is counted from these dates. A candidate named May lost the month
of "May 2019 - May 2021", an address rule could take a stretch that held
the years, and a tagger span could cover them (found 2026-11-26). The one
exception is a value that is itself identity: a birth date after its label,
a phone number, an identity number. The expectations were written before
the fix.
"""

import re

import pytest

from eval import format_set
from src.identity import detect, scan, tagger

JOBS = (
    "Backend Developer, Acme, May 2019 - May 2021\n"
    "Analyst, Northwind, Mart 2015 - Haziran 2018\n"
    "Intern, Bright Labs, 03/2013 - 09.2014\n"
    "BSc, Ege University, 2009-2013\n"
)
DATES = (
    "May 2019 - May 2021",
    "Mart 2015 - Haziran 2018",
    "03/2013 - 09.2014",
    "2009-2013",
)


@pytest.mark.parametrize(
    "name",
    ("May Chen", "June Baker", "Mart Yilmaz", "Haziran Demir", "April Ray"),
)
def test_name_that_is_a_month_keeps_dates(name: str) -> None:
    """The name goes, the months of the jobs stay."""
    content = detect.separate(f"{name}\nBackend Developer\n{JOBS}").content
    for date in DATES:
        assert date in content
    assert name.split()[1] not in content


@pytest.mark.parametrize(
    "line",
    (
        "Gül Mahallesi Lale Sokak 2016-2018",
        "Adres: Moore Caddesi 12, 2019 - 2021",
        "Mentor: Murat Aksoy 2019",
        "12 Elm Road, Springfield 03/2019 - 05/2021",
    ),
)
def test_a_cut_stretch_keeps_its_dates(line: str) -> None:
    """A rule that takes a stretch of a line leaves the dates in it."""
    content = detect.separate(f"Zerrin Kavaklı\n{line}\n").content
    for date in re.findall(r"(?:\d\d/)?(?:19|20)\d\d", line):
        assert date in content


@pytest.mark.parametrize("label", ("person", "full address", "date of birth"))
def test_tagger_span_keeps_a_job_date(label: str) -> None:
    """A span of the tagger is cut around the date it covers."""
    text = "Worked at Elm May 2019 - May 2021 there"
    start = text.index("Elm")
    span = {
        "start": start,
        "end": text.index(" there"),
        "label": label,
        "score": 1.0,
    }
    content = tagger.cut(text, [span], 0.9)
    assert "May 2019 - May 2021" in content
    assert "Elm" not in content


def test_tagger_birth_date_is_still_cut() -> None:
    """A single date the tagger calls a birth date goes."""
    text = "Born on 14 March 1990 in town"
    start = text.index("14")
    span = {
        "start": start,
        "end": text.index(" in"),
        "label": "date of birth",
        "score": 1.0,
    }
    assert "1990" not in tagger.cut(text, [span], 0.9)


@pytest.mark.parametrize(
    "line, gone",
    (
        ("Doğum tarihi: 14.03.1990", "1990"),
        ("Born in 1988", "1988"),
        ("Tel: +90 532 201 2019", "2019"),
    ),
)
def test_a_date_that_is_identity_still_goes(line: str, gone: str) -> None:
    """A birth date and a phone number are cut as before."""
    assert gone not in detect.separate(f"Zerrin Kavaklı\n{line}\n").content


def test_no_date_of_the_format_set_is_lost() -> None:
    """Over the format set with a month for a name, every date stays."""
    lost = []
    for item in format_set.read_items():
        text = f"May Haziran\n{item['text']}"
        content = detect.separate(text).content
        lost += [
            (item["id"], m.group(0))
            for m in detect.WORK_DATE.finditer(item["text"])
            if m.group(0) not in content
        ]
    assert lost == []


@pytest.mark.parametrize(
    "line",
    ("03/2013 - 09.2014", "11.2013 - 2014", "2013-04.2015 (contract)"),
)
def test_a_date_range_is_not_a_phone(line: str) -> None:
    """Mixed separators in a range do not make it a number, nor a leak."""
    assert line in detect.separate(f"Zerrin Kavaklı\n{line}\n").content
    assert scan.KIND_PHONE not in scan.scan(line)
