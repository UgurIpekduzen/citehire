"""How a lost job is counted and how its pages are drawn; no OCR runs."""

import pytest

from eval import ocr_jobs, ocr_repeat

TEXT = ocr_repeat.one_person(3, recur=False)
DRAWN = ocr_jobs.draw(TEXT, "none")[1]


def test_the_jobs_of_a_page_are_found() -> None:
    jobs = ocr_jobs.jobs_of(DRAWN)
    assert len(jobs) >= 4 and all(duties for _, duties in jobs[:-1])


def test_a_page_read_whole_loses_nothing() -> None:
    got = ocr_jobs.judged(DRAWN, "\n".join(DRAWN))
    assert got["jobs_lost"] == got["duties_lost"] == 0
    assert got["years_drawn"] == got["years_read"] > 0


def test_a_job_left_out_is_counted_once() -> None:
    header, duties = ocr_jobs.jobs_of(DRAWN)[1]
    left = [line for line in DRAWN if line not in (header, *duties)]
    got = ocr_jobs.judged(DRAWN, "\n".join(left))
    assert got["jobs_lost"] == 1 and got["duties_lost"] == len(duties)


def test_one_duty_line_lost_is_no_lost_job() -> None:
    duty = ocr_jobs.jobs_of(DRAWN)[0][1][0]
    got = ocr_jobs.judged(DRAWN, "\n".join(x for x in DRAWN if x != duty))
    assert got["jobs_lost"] == 0 and got["duties_lost"] == 1


def test_a_lost_job_of_recurring_lines_is_seen() -> None:
    """Its duty lines stand in other jobs too."""
    drawn = ocr_jobs.draw(ocr_repeat.one_person(1, recur=True), "none")[1]
    header, duties = ocr_jobs.jobs_of(drawn)[1]
    start = drawn.index(header)
    left = drawn[:start] + drawn[start + 1 + len(duties) :]
    got = ocr_jobs.judged(drawn, "\n".join(left))
    assert got["jobs_lost"] == 1 and got["duties_lost"] == len(duties)


@pytest.mark.parametrize("layout", ["left", "right", "left wide"])
def test_a_short_column_is_not_cut_from_the_page(layout: str) -> None:
    """Else the layout does not try a page read whole."""
    image, _ = ocr_jobs.draw(TEXT, layout)
    pdf = ocr_jobs.ocr_columns.pdf_of([image])
    png = ocr_jobs.ocr.load_pages(pdf)[0]
    assert len(ocr_jobs.ocr.column_pieces(png)) == 1


def test_a_reader_asks_once_for_an_image() -> None:
    asked = []
    kept = ocr_jobs.Remembered(lambda png: asked.append(png) or "text")
    assert kept(b"a") == kept(b"a") == "text" and asked == [b"a"]


def test_the_two_ways_are_counted_apart() -> None:
    header, duties = ocr_jobs.jobs_of(DRAWN)[1]
    lost = [line for line in DRAWN if line not in (header, *duties)]
    row = {"drawn": DRAWN, "seconds": 5.0, "more seconds": 8.0}
    row["before"] = {"text": "\n".join(lost), "marked": False}
    row["now"] = {"text": "\n".join(DRAWN), "marked": True}
    got = "\n".join(ocr_jobs.confirm_lines([row]))
    assert "| before | 1 (1) |" in got and "| now | 0 (0) |" in got
    assert "hold all now: 1 of 1" in got and "now than before: 0" in got


def test_the_impact_counts_from_the_drawn_page() -> None:
    drawn = {"years": [3, 0], "status": ["met", "unknown"]}
    before = {"years": [1, 0], "status": ["unknown", "unknown"]}
    row = {"drawn": drawn, "before": before, "now": drawn}
    got = "\n".join(ocr_jobs.impact_lines([row]))
    assert "| before | 2 | 1 | 1 | 1 |" in got
    assert "| now | 2 | 0 | 0 | 0 |" in got


def test_the_report_holds_no_text(monkeypatch, tmp_path) -> None:
    monkeypatch.setattr(ocr_jobs, "CONFIRM_PATH", tmp_path / "none.json")
    monkeypatch.setattr(ocr_jobs, "IMPACT_PATH", tmp_path / "no.json")
    row = {
        "id": "differ-x",
        "layout": "none",
        "drawn": DRAWN,
        "text": "secretword",
    }
    row |= {"pieces": 1, "narrow": False, "marked": False, "added": False}
    got = ocr_jobs.report([row])
    assert "secretword" not in got and "differ-x, none:" in got
