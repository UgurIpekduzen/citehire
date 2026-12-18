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


def test_a_missing_model_is_an_error(monkeypatch, tmp_path):
    """Files that are not downloaded become a retrieval error."""
    monkeypatch.setattr(config, "EMBED_DIR", tmp_path)
    with pytest.raises(retrieval.RetrievalError):
        retrieval.embed(["x"])


class Recording:
    """An embedder that keeps the texts it was given."""

    def __init__(self) -> None:
        """Start with nothing seen."""
        self.seen: list[str] = []

    def __call__(self, texts: list[str]) -> list[list[float]]:
        """Note the texts and give every one the same vector."""
        self.seen.extend(texts)
        return [[1.0, 0.0] for _ in texts]


def test_lines_and_queries_carry_their_prefix():
    """The model reads a line as a passage and a requirement as a query."""
    record = Recording()
    retrieval.parts_for(["Python"], CV, record)
    assert record.seen[0].startswith(config.EMBED_PASSAGE_PREFIX)
    assert record.seen[-1] == config.EMBED_QUERY_PREFIX + "Python"


def test_a_flat_paragraph_is_cut_in_sentences():
    """One long line is not one piece."""
    flat = "Python developer at a firm. " * 100
    found = retrieval.pieces(flat)
    assert len(found) > 5
    assert all(len(p.line) <= retrieval.MAX_LINE_CHARS for p in found)
