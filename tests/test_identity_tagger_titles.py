"""A job title the tagger marks as a person is not cut.

On CVs with no identity the tagger took "Oracle Database Administrator",
"Scrum Master" and "IT Manager" for people (measured 2026-11-26), and a
title cut away is a line the match no longer reads. The expectations were
written before the fix; the spans are made by hand, no model runs.
"""

import pytest

from src.identity import tagger


def cut(piece: str, label: str = "person") -> str:
    """Cut a text whose whole piece the tagger marked with a score of 1."""
    text = f"Worked as {piece} for two years."
    start = text.index(piece)
    span = {
        "start": start,
        "end": start + len(piece),
        "label": label,
        "score": 1.0,
    }
    return tagger.cut(text, [span], 0.9)


@pytest.mark.parametrize(
    "title",
    (
        "Oracle Database Administrator",
        "Sr. Oracle Database Administrator",
        "Scrum Master",
        "IT Manager",
        "IT Project Manager",
        "Project manager",
        "Java Developer",
        "Senior Java Developer",
        "Accountant",
        "Yazılım Mühendisi",
    ),
)
def test_job_title_is_left(title: str) -> None:
    """A span that ends in a title word is no person."""
    assert title in cut(title)


@pytest.mark.parametrize(
    "name",
    ("Murat Aksoy", "Zerrin Kavaklı", "Ayşenin", "Grace Hopper", "Mark Stone"),
)
def test_person_is_still_cut(name: str) -> None:
    """A name is cut as before."""
    assert name not in cut(name)


def test_title_before_a_name_does_not_save_it() -> None:
    """A span that ends in the name is cut, title and all."""
    assert "Aksoy" not in cut("Manager Murat Aksoy")


def test_address_with_a_title_word_is_cut() -> None:
    """The rule is for people only: an address is cut as before."""
    piece = "12 Support Road"
    assert piece not in cut(piece, "full address")
