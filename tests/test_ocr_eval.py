import io

import pytest
from PIL import Image

from eval import ocr_cases, ocr_text

LINES = ["Data Engineer, Acme Corp, 2019-2024", "Skills", "Python, SQL"]


def test_identical_text_scores_one() -> None:
    text = "\n".join(LINES)
    assert ocr_text.token_f1(text, text) == 1.0
    assert ocr_text.line_recall(text, LINES) == 1.0


def test_reading_order_does_not_change_the_token_score() -> None:
    assert ocr_text.token_f1("sql python", "python sql") == 1.0


def test_a_missing_and_a_wrong_word_lower_the_score() -> None:
    score = ocr_text.token_f1("python sqI", "python sql")
    assert score == pytest.approx(0.5)


def test_turkish_letters_are_words() -> None:
    assert ocr_text.tokens("İş Deneyimi, Eğitim") == [
        "iş",
        "deneyimi",
        "eğitim",
    ]
    assert ocr_text.token_f1("eğitim", "egitim") == 0.0


def test_both_empty_is_one_and_one_empty_is_zero() -> None:
    assert ocr_text.token_f1("", "") == 1.0
    assert ocr_text.token_f1("", "python") == 0.0


def test_line_recall_ignores_case_and_spacing_only() -> None:
    read = "data engineer,  ACME corp, 2019-2024\nskills"
    assert ocr_text.line_recall(read, LINES) == pytest.approx(2 / 3)


def test_a_page_is_made_for_every_condition_and_language() -> None:
    for condition in ocr_cases.CONDITIONS:
        for language in ("en", "tr"):
            page = ocr_cases.render(3, language, condition)
            with Image.open(io.BytesIO(page.png)) as image:
                width = ocr_cases.PAGE_SIZE[0]
                assert image.width == width // (
                    2 if condition == "lowres" else 1
                )
            assert page.lines[0] == "Candidate C-1003"


def test_the_same_seed_gives_the_same_page() -> None:
    first = ocr_cases.render(5, "en", "scan")
    assert first == ocr_cases.render(5, "en", "scan")
    assert first.png != ocr_cases.render(6, "en", "scan").png


def test_the_text_has_the_headings_of_its_language() -> None:
    assert "Eğitim" in ocr_cases.flat_lines(1, "tr")
    assert "Education" in ocr_cases.flat_lines(1, "en")


def test_an_unknown_condition_is_refused() -> None:
    with pytest.raises(ValueError, match="unknown"):
        ocr_cases.render(1, "en", "blurry")
