"""Tests for the retrieval of the lines of a long CV (no model)."""

import pytest

import config
from src.knowledge import retrieval

CV = """HEAD

EXPERIENCE
Dev, Acme Ltd    2020 - present
- Built things in Python
- Wrote docs
Cook, Diner    2015 - 2018
- Fried eggs

EDUCATION
BSc Maths, Some University, 2012 - 2016
"""


def fake_embed(texts: list[str]) -> list[list[float]]:
    """Make vectors where a text about Python points one way."""
    return [[1.0, 0.0] if "Python" in t else [0.0, 1.0] for t in texts]


def test_bullets_carry_their_job():
    """A bullet under a job holds the job's heading line."""
    found = retrieval.pieces(CV)
    bullet = next(p for p in found if p.line == "- Fried eggs")
    assert bullet.heading == "Cook, Diner    2015 - 2018"
    study = next(p for p in found if p.line.startswith("BSc"))
    assert study.heading == ""


def test_the_nearest_line_comes_with_its_heading():
    """The line about the query is shown under its job's heading."""
    parts = retrieval.parts_for(["Python"], CV, fake_embed, budget=10)
    assert parts == [
        "Dev, Acme Ltd    2020 - present\n- Built things in Python"
    ]


def test_a_heading_is_shown_once():
    """Two bullets of one job share one heading line."""
    parts = retrieval.parts_for(["Python"], CV, fake_embed, budget=60)
    assert parts[0].count("Dev, Acme Ltd") == 1
    assert "- Wrote docs" in parts[0] or "- Built things" in parts[0]


def test_a_part_keeps_the_order_of_the_cv():
    """The chosen lines are in the order the CV has them."""
    parts = retrieval.parts_for(["Python"], CV, fake_embed, budget=10_000)
    assert parts[0].index("HEAD") < parts[0].index("Dev, Acme")
    assert parts[0].index("Dev, Acme") < parts[0].index("BSc")


def test_the_budget_comes_from_the_setting(monkeypatch):
    """Without a given budget the setting decides."""
    monkeypatch.setattr(config, "RETRIEVAL_BUDGET_CHARS", 10)
    small = retrieval.parts_for(["Python"], CV, fake_embed)[0]
    assert len(small) < len(CV) / 2


def refuse(*args, **kwargs):
    """A stand-in for urlopen that always fails."""
    raise OSError("refused")


def test_a_server_that_fails_is_an_error(monkeypatch):
    """A refused connection becomes a retrieval error."""
    monkeypatch.setattr(retrieval.urllib.request, "urlopen", refuse)
    with pytest.raises(retrieval.RetrievalError):
        retrieval.embed(["x"])


def test_a_flat_paragraph_is_cut_in_sentences():
    """One long line is not one piece."""
    flat = "Python developer at a firm. " * 100
    found = retrieval.pieces(flat)
    assert len(found) > 5
    assert all(len(p.line) <= retrieval.MAX_LINE_CHARS for p in found)
