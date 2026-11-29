"""Markdown marks around headings are taken off the OCR model's answer."""

import io
import json

import pytest

from src.identity import detect
from src.knowledge import ocr, padding


@pytest.mark.parametrize(
    ("answer", "plain"),
    [
        ("**SKILLS**  ", "SKILLS  "),
        ("# SUMMARY", "SUMMARY"),
        ("### **Experience**", "Experience"),
        ("**Address**:", "Address:"),
        ("**Skills:** Python, Docker", "Skills: Python, Docker"),
        ("**Skills**: Python, Docker", "Skills: Python, Docker"),
        ("  **Work Experience**", "  Work Experience"),
    ],
)
def test_the_marks_of_a_heading_go(answer: str, plain: str) -> None:
    assert ocr.plain_headings(answer) == plain


@pytest.mark.parametrize(
    "line",
    [
        "Wrote C# services",
        "#1 seller of the year",
        "- **Python** and Docker",
        "**Lead** developer at **Northwind**",
        "Rated 5** by two partners",
        "def power(a, b): return a ** b",
    ],
)
def test_what_is_no_heading_mark_stays(line: str) -> None:
    assert ocr.plain_headings(line) == line


def test_the_answer_of_the_model_comes_plain(monkeypatch) -> None:
    body = {"message": {"content": "# SUMMARY\n**SKILLS**\n- SQL"}}
    monkeypatch.setattr(
        ocr.urllib.request,
        "urlopen",
        lambda *a, **k: io.BytesIO(json.dumps(body).encode()),
    )
    assert ocr.recognise_page(b"png") == "SUMMARY\nSKILLS\n- SQL"


def test_a_bold_skill_list_counts_as_a_list() -> None:
    line = ocr.plain_headings("**Skills**: Python, Docker")
    assert padding.is_list_line(line)


@pytest.mark.parametrize(
    "heading", ["**Address**", "# Address", "**ADDRESS:**", "<h2>Adres</h2>"]
)
def test_a_marked_address_heading_is_known(heading: str) -> None:
    """The address under it is cut, as under the plain heading."""
    text = f"Deniz Arslan\nDeveloper\n\n{heading}\n12 Oak Close\n"
    assert "Oak" not in detect.separate(text).content
