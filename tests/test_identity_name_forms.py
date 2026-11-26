"""The candidate's name written with a suffix or without Turkish letters.

Once the name is known its words are removed from the whole CV, but
"Ayşenin" (a suffix with no apostrophe) and "ayse" or "ISIK" (typed with
plain letters) stayed (found 2026-11-26). The expectations were written
before the fix. Words that only start like the name must stay.
"""

import pytest

from src.identity import detect


def content(name: str, line: str) -> str:
    """The content of a CV with the name on top and the line below."""
    text = f"{name}\nBackend Developer\n{line}\nSkills: Python\n"
    return detect.separate(text).content


@pytest.mark.parametrize(
    "name, line, gone",
    (
        ("Ayşe Demir", "Ayşenin projesi ödül aldı", "Ayşe"),
        ("Ayşe Demir", "Ekip Ayşeye teşekkür etti", "Ayşe"),
        ("Ayşe Demir", "Demirle birlikte yürütüldü", "Demir"),
        ("Ayşe Demir", "Demirden gelen öneri", "Demir"),
        ("Ayşe Demir", "yazan: ayse demir", "ayse"),
        ("Ayşe Demir", "AYSE DEMIR", "AYSE"),
        ("İpek Işık", "kayıt: ipek isik", "isik"),
        ("İpek Işık", "IPEK ISIK", "ISIK"),
        ("Gülşah Öztürk", "gulsah.o sayfası, Ozturk", "Ozturk"),
        ("Ayse Yilmaz", "İmza: Ayşe Yılmaz, şef", "Ayşe"),
    ),
)
def test_form_of_the_name_is_cut(name: str, line: str, gone: str) -> None:
    """The suffixed or plain-letter form does not stay."""
    assert gone not in content(name, line)


@pytest.mark.parametrize(
    "name, line",
    (
        ("Ayşe Demir", "Demirbaş kayıtlarını tuttu"),
        ("Ayşe Demir", "Ayşegül ile çalıştı"),
        ("Can Öztürk", "Canada ve canlı sistemler"),
        ("Ali Şen", "Sen Raporu hazırlandı"),
        ("John Mart", "Worked with Martin Fowler's patterns"),
        ("Mark Stone", "Marketing and Markdown, Stones"),
    ),
)
def test_other_words_stay(name: str, line: str) -> None:
    """A longer word, a short name's look-alike or English stays."""
    assert line in content(name, line)


def test_dates_and_jobs_stay() -> None:
    """Job lines and their years are untouched."""
    line = "Developer, Demirkol Yazılım, 2019 - 2023"
    assert line in content("Ayşe Demir", line)
