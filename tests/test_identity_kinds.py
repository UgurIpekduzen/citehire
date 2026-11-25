"""Addresses, birth dates, identity numbers and other people's names."""

import pytest

from eval import demo_set, golden
from src.identity import detect, scan

TOP = "Backend Developer\n"
JOBS = "Backend Developer, Acme, 2019 - 2023\nPython, SQL\n"


def content_of(fragment: str) -> str:
    """Return the content of a CV that holds a fragment under the title."""
    return detect.separate(f"{TOP}{fragment}\n{JOBS}").content


def tckn(first_nine: str) -> str:
    """Make a Turkish ID number from nine digits by the check digits."""
    d = [int(ch) for ch in first_nine]
    tenth = ((sum(d[0:9:2]) * 7) - sum(d[1:8:2])) % 10
    d.append(tenth)
    d.append(sum(d) % 10)
    return "".join(str(n) for n in d)


@pytest.mark.parametrize(
    ("fragment", "gone"),
    [
        ("Adres: Çiçek Sokak No: 5, Kadıköy", "Çiçek"),
        ("Address: 5 Oak Lane, Leeds", "Oak"),
        ("Atatürk Mah. Gül Sok. No: 5 Kadıköy/İstanbul", "Gül Sok"),
        ("Barış Cad. No: 12 Daire 4", "Barış"),
        ("221 Baker Street, London NW1", "Baker"),
        ("12 Elm Avenue, Apt 3, Austin, TX 78701", "Elm"),
        ("Posta Kodu: 34710", "34710"),
    ],
)
def test_a_street_address_is_cut(fragment: str, gone: str) -> None:
    result = detect.separate(f"{TOP}{fragment}\n{JOBS}")
    assert gone not in result.content and detect.ADDRESS in result.content
    assert dict(result.cut)[detect.ADDRESS] >= 1


def test_an_address_beside_other_contacts_keeps_them() -> None:
    line = "a.b@example.com | 12 Elm Avenue, Austin | www.example.com/me"
    content = content_of(line)
    assert "[EMAIL]" in content and "[LINK]" in content
    assert detect.ADDRESS in content and "Elm" not in content


@pytest.mark.parametrize(
    "fragment",
    [
        "Istanbul, Turkey",
        "Location: Antalya",
        "Worked in the Mahalle project team",
        "Sold 10000 Euro of contracts",
    ],
)
def test_a_place_or_an_ordinary_line_is_left(fragment: str) -> None:
    assert fragment in content_of(fragment)


@pytest.mark.parametrize(
    ("fragment", "gone"),
    [
        ("Doğum Tarihi: 14.03.1990", "1990"),
        ("Doğum yeri ve tarihi: İstanbul, 14/03/1990", "1990"),
        ("Born 14 March 1990", "March"),
        ("Date of birth: March 14, 1990", "March"),
        ("DOB: 1990-03-14", "1990"),
        ("Doğum: 14 Mart 1990", "Mart"),
        ("Born in 1990", "1990"),
    ],
)
def test_a_birth_date_after_its_word_is_cut(fragment: str, gone: str) -> None:
    result = detect.separate(f"{TOP}{fragment}\n{JOBS}")
    assert gone not in result.content and detect.BIRTH in result.content


@pytest.mark.parametrize(
    "fragment",
    [
        "Python developer, 01.2019 - 03.2023",
        "B.Sc. Computer Science, 2011 - 2015",
        "Started 14 March 2019 at Acme",
        "Released version 2.0 in 2020",
    ],
)
def test_a_date_without_the_word_is_left(fragment: str) -> None:
    assert fragment in content_of(fragment)


def test_a_bare_national_id_with_good_check_digits_is_cut() -> None:
    number = tckn("123456789")
    result = detect.separate(f"{TOP}{number}\n{JOBS}")
    assert number not in result.content and detect.ID_NUMBER in result.content
    assert result.identity.phones == ()


def test_eleven_digits_with_wrong_check_digits_are_not_an_id() -> None:
    number = tckn("123456789")
    wrong = number[:-1] + str((int(number[-1]) + 1) % 10)
    assert not detect.valid_tckn(wrong)
    assert detect.ID_NUMBER not in content_of(wrong)


@pytest.mark.parametrize(
    ("fragment", "gone"),
    [
        ("T.C. Kimlik No: 11111111111", "11111111111"),
        ("TCKN 22222222222", "22222222222"),
        ("Passport: U12345678", "U12345678"),
        ("Pasaport No: TR 1234567", "1234567"),
        ("SSN: 123-45-6789", "123-45"),
        ("Driver's license no: D1234567", "D1234567"),
    ],
)
def test_an_id_after_its_word_is_cut(fragment: str, gone: str) -> None:
    content = content_of(fragment)
    assert gone not in content and detect.ID_NUMBER in content


def test_a_phone_with_a_leading_zero_is_still_a_phone() -> None:
    result = detect.separate(f"{TOP}0532 111 22 33\n{JOBS}")
    assert len(result.identity.phones) == 1 and not result.cut


@pytest.mark.parametrize(
    ("fragment", "gone"),
    [
        ("Reference: Jane Doe, Director", "Jane"),
        ("Referans: Ayşe Yılmaz", "Ayşe"),
        ("Reports to Mark Twain", "Twain"),
        ("Supervisor: Dr. Elif Kaya", "Kaya"),
        ("Line manager: Omar Hassan", "Omar"),
        ("Reference - Jane Doe", "Jane"),
    ],
)
def test_the_name_of_another_person_is_cut(fragment: str, gone: str) -> None:
    content = content_of(fragment)
    assert gone not in content and detect.PERSON in content


@pytest.mark.parametrize(
    "fragment",
    [
        "Project Manager Backend Team",
        "Manager: Engineering Director",
        "Reports to Head of Sales",
        "Reference: available on request",
        "Account manager for retail clients",
        "Product Manager - Associate Director",
        "Program Manager: IT Audit Project Manager",
        "Prepared the Reports to Higher Authorities",
        "Sales Supervisor - Regional Team",
    ],
)
def test_a_title_or_a_phrase_is_not_a_person(fragment: str) -> None:
    assert fragment in content_of(fragment)


def test_what_is_cut_is_counted_and_not_kept() -> None:
    text = (
        f"{TOP}Adres: Çiçek Sokak No: 5, Kadıköy\nDoğum Tarihi: 14.03.1990\n"
        f"Passport: U12345678\nReference: Jane Doe\n{JOBS}"
    )
    result = detect.separate(text)
    assert dict(result.cut) == {
        detect.ADDRESS: 1,
        detect.BIRTH: 1,
        detect.ID_NUMBER: 1,
        detect.PERSON: 1,
    }
    fields = set(detect.IdentityRecord.__dataclass_fields__)
    assert fields == {"name", "emails", "phones", "links"}
    shown = repr(result.identity)
    assert "1990" not in shown and "Jane" not in shown


def test_the_scan_flags_each_new_kind_in_a_text() -> None:
    assert scan.KIND_ADDRESS in scan.scan("221 Baker Street, London")
    assert scan.KIND_BIRTH in scan.scan("Born 14 March 1990")
    assert scan.KIND_ID in scan.scan("Passport: U12345678")
    assert scan.KIND_PERSON in scan.scan("Reports to Mark Twain")
    assert scan.scan(f"{TOP}{JOBS}") == set()


def test_the_scan_is_quiet_after_the_separation() -> None:
    text = (
        f"{TOP}221 Baker Street, London\nBorn 14 March 1990\n"
        f"Passport: U12345678\nReference: Jane Doe\n{JOBS}"
    )
    assert scan.scan(detect.separate(text).content) == set()


def test_no_clean_cv_loses_a_word_to_a_new_kind() -> None:
    texts = [
        candidate.cv_text
        for example in golden.load()
        if example.kind == "ranking"
        for candidate in example.candidates
    ]
    assert len(texts) >= 40
    for text in texts:
        assert detect.separate(text).cut == ()


def test_only_the_demo_cv_that_states_a_birth_date_is_cut() -> None:
    cut = {
        c.key: dict(detect.separate(c.text).cut)
        for c in demo_set.CANDIDATES
        if detect.separate(c.text).cut
    }
    assert cut == {"D07": {detect.BIRTH: 1}}


@pytest.mark.parametrize(
    "dates",
    ["01.2019 - 03.2023", "01/2019-03/2023", "(02.2020) – (11.2022)"],
)
def test_job_dates_written_as_month_and_year_are_not_a_phone(
    dates: str,
) -> None:
    result = detect.separate(f"{TOP}Engineer, Acme, {dates}\n{JOBS}")
    assert dates in result.content and result.identity.phones == ()


def test_an_address_leaves_the_dates_written_after_it() -> None:
    line = "12 Elm Road, 03/2019 - 05/2021, Austin"
    content = content_of(line)
    assert "03/2019 - 05/2021" in content and "Elm" not in content
