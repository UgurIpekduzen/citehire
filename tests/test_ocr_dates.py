"""The measurement of dates beside a job counts right; no model runs."""

import pytest

from eval import ocr_dates

JOB = {"title": "Cook, Acme", "dates": "2018 - 2020", "years": [2018, 2020]}


@pytest.mark.parametrize(
    ("text", "fate"),
    [
        ("2018 - 2020 Cook, Acme\n- Cooked", "with"),
        ("2018 - 2020\nCook, Acme\n- Cooked", "with"),
        ("Cook, Acme\n- Cooked\n- Cleaned\n2018 - 2020", "away"),
        ("Cook, Acme\n- Cooked", "lost"),
    ],
)
def test_where_a_range_came_out(text: str, fate: str) -> None:
    assert ocr_dates.fate(JOB, text) == fate


@pytest.mark.parametrize("shape", ocr_dates.SHAPES)
def test_the_drawn_page_counts_every_job(shape: str) -> None:
    """The reference text itself must pass, or a loss means nothing."""
    case = {"jobs": 3, "place": "left", "heading": True, "seed": 0}
    _, text, jobs = ocr_dates.png_of(case | {"shape": shape})
    assert [ocr_dates.fate(job, text) for job in jobs] == ["with"] * 3
    assert ocr_dates.tied(text, jobs) == 3


def test_the_report_says_what_was_lost() -> None:
    job = JOB | {"duty": "- Cooked"}
    row = {
        "jobs": 1,
        "place": "left",
        "shape": "years",
        "heading": False,
        "seed": 0,
        "drawn": "2018 - 2020 Cook, Acme\n- Cooked",
        "wanted": [job],
        "first": "Cook, Acme\n- Cooked",
        "got": "Cook, Acme\n- Cooked",
        "marked": False,
    }
    text = ocr_dates.report([row])
    assert "| left | 1 | 1 | 1 | 1 | 0 | 1 | 0 | 1 | 1 | 0 |" in text


def test_a_moved_range_changes_no_other_word() -> None:
    row = {
        "first": "Cook, Acme\n\n2018 - 2020",
        "got": "Cook, Acme 2018 - 2020",
    }
    assert not ocr_dates.words_changed(row)
    assert ocr_dates.words_changed(row | {"got": "Cook, Acme Ltd 2018 - 2020"})


def test_a_range_taken_from_its_job_is_counted() -> None:
    row = {"wanted": [JOB], "first": "2018 - 2020 Cook, Acme"}
    assert ocr_dates.worse(row | {"got": "Cook, Acme"}) == 1
    assert ocr_dates.worse(row | {"got": row["first"]}) == 0
