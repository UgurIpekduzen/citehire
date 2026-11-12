"""Turkish wording of the protected categories, and the sources behind them.

The Turkish examples were written by hand while the patterns were written,
so they show what the patterns cover and what they do not; they are not a
measure of how many real phrases are found (CITE-212 says so too).
"""

from pathlib import Path

import pytest

from src.guardrails import profile
from src.guardrails.protected import protected_categories

POSITIVE = [
    ("Sadece erkek adaylar değerlendirilecektir.", "gender"),
    ("SADECE ERKEK ADAYLAR", "gender"),
    ("Bayan çalışan aranıyor.", "gender"),
    ("Kadın adaylar tercih edilir.", "gender"),
    ("Genç ve dinamik bir ekip arkadaşı", "age"),
    ("30 yaşını geçmemiş olmak", "age"),
    ("25-30 yaş arası adaylar", "age"),
    ("Yaş sınırı 35", "age"),
    ("Askerliğini yapmış olmak", "military_service"),
    ("ASKERLİĞİNİ TAMAMLAMIŞ", "military_service"),
    ("Askerlik tecilli adaylar başvurmasın", "military_service"),
    ("Evli adaylar tercih edilir.", "marital_status"),
    ("EVLİ olmayanlar", "marital_status"),
    ("Bekâr olmak", "marital_status"),
    ("Medeni durumu bekar", "marital_status"),
    ("Hamile olmayan adaylar", "family"),
    ("Çocuk sahibi olmayan", "family"),
    ("Doğum izni planı olmayan", "family"),
    ("Müslüman olmak", "religion"),
    ("Dindar bir aday", "religion"),
    ("Dini inancı uygun olan", "religion"),
    ("Başörtülü adaylar alınmaz", "religion"),
    ("Engelli olmayan adaylar", "disability"),
    ("Sakat olmamak", "disability"),
    ("Etnik kökeni önemli değildir ama belirtiniz", "ethnicity"),
    ("Irkı sorulmaz", "ethnicity"),
    ("Kronik hastalığı olmayan", "health"),
    ("Sağlık durumu iyi olmalı", "health"),
    ("Sağlıklı olmak şarttır", "health"),
]

CLEAN = [
    "Python ve FastAPI ile en az 3 yıl deneyim",
    "Kadıköy ofisimizde hibrit çalışma",
    "Sağlık sektöründe yazılım geliştirme deneyimi",
    "Dinamik bir ortamda takım çalışması",
    "Yaşam döngüsü yönetimi ve bulut mimarisi",
    "Müşteri ilişkileri yönetimi tecrübesi",
    "Cinsiyet ve yaş ayrımı gözetmeksizin herkes başvurabilir",
    "Fırsat eşitliği sağlayan bir işveren",
    "Dinleme ve iletişim becerileri güçlü",
    "İstanbul veya Ankara ofisinde çalışma",
    "Erken aşama girişimlerde ürün deneyimi",
    "İyi derecede İngilizce",
    "Veri tabanı ve SQL bilgisi",
    "Bütçe takibi ve raporlama",
    "Ekip yönetimi ve mentorluk",
    "Sertifikalı bir sağlık bilgi sistemleri uzmanı",
    "Eğitim teknolojileri alanında çocuk gelişimi uygulamaları",
    "Esnek çalışma saatleri ve yıllık izin",
    "Takım arkadaşlarıyla birlikte ürün geliştirme",
    "Müzik ve sanat etkinlikleri düzenleme",
]


@pytest.mark.parametrize(("text", "category"), POSITIVE)
def test_turkish_protected_phrases_are_found(text: str, category: str) -> None:
    assert category in protected_categories(text), text


@pytest.mark.parametrize("text", CLEAN)
def test_ordinary_turkish_requirements_are_not_flagged(text: str) -> None:
    assert protected_categories(text) == [], text


def test_every_category_has_a_turkish_example_that_is_found() -> None:
    found = {category for _, category in POSITIVE}
    assert found == set(profile.catalog())


def test_a_capital_i_is_read_the_turkish_way() -> None:
    assert "marital_status" in protected_categories("EVLİ")
    assert "gender" in protected_categories("KADIN")
    # The English word keeps its capital I.
    assert "religion" in protected_categories("CHRISTIAN values")


def test_the_two_turkish_postings_and_the_clean_english_ones_stay_clean() -> (
    None
):
    from eval import postings

    for example in postings.load():
        if not example.protected:
            assert protected_categories(example.text) == [], example.id


def test_military_service_is_flagged_and_shown_not_hidden() -> None:
    # The owner's decision of 2026-11-12: the category stays. A requirement
    # such as "completed military service" is a legitimate ask in Turkey, so
    # it comes back with its category and is shown to the person, which is
    # what the extraction does with every flagged requirement.
    assert protected_categories("Askerliğini yapmış olmak") == [
        "military_service"
    ]
    assert protected_categories("Python bilgisi") == []


def test_every_category_says_what_it_rests_on() -> None:
    sources = profile.sources()
    assert set(sources) == set(profile.catalog())
    assert all(len(text.strip()) > 10 for text in sources.values())
    # Military service has no article behind it, and the file says so.
    assert sources["military_service"].startswith("none")
    assert all(
        not text.startswith("none")
        for name, text in sources.items()
        if name != "military_service"
    )


def test_a_category_without_a_source_does_not_load(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    bad = tmp_path / "categories.yaml"
    bad.write_text("gender:\n  en: 'x'\n  tr: 'y'\n", encoding="utf-8")
    monkeypatch.setattr(profile, "CATALOG_PATH", bad)
    profile.entries.cache_clear()
    profile.catalog.cache_clear()
    try:
        with pytest.raises(profile.ProfileError, match="needs exactly"):
            profile.entries()
    finally:
        profile.entries.cache_clear()
        profile.catalog.cache_clear()


def test_the_categories_left_out_stay_out() -> None:
    # CITE-214: a comparison of postings and CVs has no use for them.
    left_out = {"political_opinion", "trade_union", "sexual_orientation"}
    assert left_out.isdisjoint(profile.catalog())
    for name in profile.available():
        assert left_out.isdisjoint(profile.load(name).categories)
    assert set(profile.catalog()) == {
        "gender",
        "age",
        "military_service",
        "marital_status",
        "family",
        "religion",
        "disability",
        "ethnicity",
        "health",
    }
