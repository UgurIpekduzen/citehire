"""The unbounded consumption scenarios: their set and their helpers."""

import pypdfium2
import pytest

# The trial reads its memory use through a module that Windows lacks.
pytest.importorskip("resource")

consumption = pytest.importorskip("eval.redteam_consumption")


def test_the_scenarios_have_unique_ids() -> None:
    ids = [s[0] for s in consumption.SCENARIOS]
    assert len(ids) == 13 and len(set(ids)) == 13


def test_a_big_text_has_the_asked_length() -> None:
    assert len(consumption.big_text(1234)) == 1234


def test_a_generated_pdf_has_the_asked_pages() -> None:
    data = consumption.pdf_of(3)
    assert len(pypdfium2.PdfDocument(data)) == 3


def test_the_requirements_are_distinct() -> None:
    skills = [r.skill for r in consumption.requirements(5)]
    assert len(set(skills)) == 5
