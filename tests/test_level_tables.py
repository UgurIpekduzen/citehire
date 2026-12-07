"""Tests of the importance read from a table of skills."""

import json

import pytest

from src.knowledge import job_posting, level_tables, ollama

ROWS = """| Skill | Level |
|---|---|
| Python | Good |
| Kubernetes | Expert |
"""
LEGEND = "Basic and Good are required; Expert is preferred.\n\n"


def importance(posting: str) -> dict[str, str]:
    """Return the importance of each row by the skill in its first cell."""
    return {
        row.split("|")[1].strip(): says
        for row, says in level_tables.row_importance(posting).items()
    }


def test_a_legend_gives_each_row_its_importance() -> None:
    """Levels named in the legend decide their rows."""
    assert importance(LEGEND + ROWS) == {
        "Python": "required",
        "Kubernetes": "preferred",
    }


def test_a_turkish_legend_with_a_capital_level() -> None:
    """A dotted capital in a cell matches the legend's small letter."""
    posting = (
        "Temel düzey tercih sebebidir; iyi düzey zorunludur.\n\n"
        "| Yetkinlik | Seviye |\n|---|---|\n"
        "| Python | İyi |\n| Docker | Temel |\n"
    )
    assert importance(posting) == {
        "Python": "required",
        "Docker": "preferred",
    }


def test_a_cell_that_is_a_strength_word_decides() -> None:
    """No legend is needed when the column says it."""
    posting = (
        "| Skill | Need |\n|---|---|\n"
        "| Bonus calculation | **Required** |\n| dbt | Nice to have |\n"
    )
    assert importance(posting) == {
        "Bonus calculation": "required",
        "dbt": "preferred",
    }


@pytest.mark.parametrize(
    "text",
    [
        "Good communication is required.\n\n",
        "Good is required; Expert is not required.\n\n",
        "Good and Expert are required or preferred.\n\n",
        "Good is required. Expert is preferred. Good is a plus.\n\n",
        "",
    ],
)
def test_an_unclear_legend_is_not_used(text: str) -> None:
    """A partial, negated or two-minded legend leaves the model's word."""
    assert level_tables.row_importance(text + ROWS) == {}


def test_extraction_follows_the_table() -> None:
    """The legend overrules the importance the model gave a row."""
    items = [
        {
            "skill": "Python",
            "importance": "preferred",
            "min_years": None,
            "quote": "Python | Good",
        }
    ]
    content = json.dumps({"title": None, "requirements": items})
    result = job_posting.extract(
        LEGEND + ROWS,
        lambda *_: ollama.ChatResult(content, 1, 1, 1.0),
    )
    assert [r.importance for r in result.requirements] == ["required"]
