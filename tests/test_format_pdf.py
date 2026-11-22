"""The PDF measurement: drawing, the cells that changed, the report."""

import json
from pathlib import Path

import pytest

from eval import format_pdf as pdf
from src.knowledge import ocr


def cell(layout: str, given: str, skill: str = "Python") -> dict:
    return {
        "id": "F01",
        "variant": "standard",
        "layout": layout,
        "source": "hand",
        "turn": 0,
        "kind": "direct",
        "skill": skill,
        "expected": "met",
        "given": given,
    }


def test_a_text_is_wrapped_to_the_width() -> None:
    lines = pdf.wrap("word " * 60, 40)
    assert all(len(line) <= 40 for line in lines) and len(lines) > 1


def test_a_blank_line_stays_a_blank_line() -> None:
    assert pdf.wrap("a\n\nb", 40) == ["a", "", "b"]


def test_a_short_cv_is_one_page() -> None:
    pages = pdf.draw_pages(["line"] * 10, "single")
    assert len(pages) == 1


def test_a_long_cv_goes_on_to_a_second_page() -> None:
    fit = pdf.page_lines("single")
    assert len(pdf.draw_pages(["line"] * (fit + 5), "single")) == 2


def test_two_columns_hold_twice_the_lines() -> None:
    fit = pdf.page_lines("double")
    assert len(pdf.draw_pages(["line"] * (2 * fit), "double")) == 1


def test_the_two_layouts_draw_different_pages() -> None:
    lines = ["a line of text"] * 20
    single = pdf.draw_pages(lines, "single")[0].tobytes()
    double = pdf.draw_pages(lines, "double")[0].tobytes()
    assert single != double


def test_the_pdf_is_a_scan_the_pipeline_reads_with_the_model() -> None:
    data = pdf.make_pdf("Backend developer\nPython and SQL", "single")
    (page,) = ocr.load_pages(data)
    assert page.text is None and page.png is not None


def test_the_items_are_the_standard_and_noisy_shapes() -> None:
    items = pdf.wanted_items()
    assert {i["variant"] for i in items} == {"standard", "noisy"}
    assert len(items) == 32


def test_a_cell_right_as_text_and_wrong_as_a_pdf_is_listed() -> None:
    text = [cell("single", "met") | {"layout": "x"}]
    lost = pdf.changed_cells([cell("double", "unknown")], text)
    assert lost == [
        "F01 Python (direct, standard, double): unknown (expected met)"
    ]


def test_a_cell_wrong_as_text_too_is_not_listed() -> None:
    text = [cell("single", "unknown")]
    assert pdf.changed_cells([cell("double", "unknown")], text) == []


def test_the_share_has_an_interval() -> None:
    assert pdf.share(
        [cell("single", "met"), cell("single", "met")]
    ).startswith("2/2 = 1.00")


def test_the_report_comes_from_the_kept_runs(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    fid = [
        {
            "id": "F01",
            "variant": v,
            "layout": layout,
            "line_recall": 0.9,
            "token_f1": 0.99,
            "lost": ["a lost line"],
            "pages": 1,
            "seconds": 5.0,
            "error": "",
        }
        for v in pdf.SHAPES
        for layout in pdf.LAYOUTS
    ]
    cells = [cell(layout, "met") for layout in pdf.LAYOUTS]
    cells += [
        cell(layout, "met") | {"variant": "noisy"} for layout in pdf.LAYOUTS
    ]
    runs = tmp_path / "runs.json"
    runs.write_text(json.dumps({"fidelity": fid, "cells": cells}))
    monkeypatch.setattr(pdf, "RUNS_PATH", runs)
    text = pdf.report()
    assert "## The read text" in text and "## The judgement" in text
    assert "Limits" in text and "PDFs that could not be read: 0 of 4" in text
