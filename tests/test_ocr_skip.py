"""How a page's skip is judged; no OCR runs."""

import json

import config
from eval import format_pdf, identity_unseen, ocr_skip
from src.knowledge import ocr

DRAWN = [f"line number {n} about warehouse planning" for n in range(20)]


def test_a_page_read_whole_has_no_skip() -> None:
    got = ocr_skip.judged(DRAWN, "\n".join(DRAWN))
    assert got["missing"] == 0 and not got["skip"]


def test_the_top_left_out_is_a_skip() -> None:
    drawn = [f"alpha{n} bravo{n} charlie{n}" for n in range(20)]
    got = ocr_skip.judged(drawn, "\n".join(drawn[6:]))
    assert got["skip"] and got["where"] == "top"
    assert got["longest"] == 6


def test_one_line_lost_is_no_skip() -> None:
    drawn = [f"alpha{n} bravo{n} charlie{n}" for n in range(20)]
    got = ocr_skip.judged(drawn, "\n".join(drawn[1:]))
    assert got["missing"] == 1 and not got["skip"]


def test_a_page_holds_what_is_drawn_on_it() -> None:
    text = "\n".join(f"line {n}" for n in range(200))
    pages = ocr_skip.drawn_pages(text, "single")
    assert len(pages) == len(
        format_pdf.draw_pages(format_pdf.wrap(text, 78), "single")
    )


def test_the_report_holds_no_text(tmp_path, monkeypatch) -> None:
    monkeypatch.setattr(ocr_skip, "REPAIR_PATH", tmp_path / "none.json")
    monkeypatch.setattr(ocr_skip, "LONG_PATH", tmp_path / "none-long.json")
    row = {"id": "x", "layout": "single", "page": 1, "ink": 1000}
    rows = [
        {**row, "chars": 900, **ocr_skip.judged(DRAWN, "\n".join(DRAWN))},
        {**row, "chars": 100, **ocr_skip.judged(DRAWN, "nothing")},
    ]
    got = ocr_skip.report(rows)
    assert "warehouse" not in got and "catches 1 of 1" in got


def test_lines_only_the_top_holds_are_counted() -> None:
    top = "alpha bravo charlie\ndelta echo foxtrot\nhalf cut li"
    assert ocr.top_lines_missing(top, "something else entirely") == 2
    assert ocr.top_lines_missing(top, top) == 0


def test_words_written_again_are_counted() -> None:
    page = "alpha bravo charlie delta echo"
    assert ocr_skip.repeats(page, page) == 0
    assert ocr_skip.repeats(page, f"{page}\n{page}") >= 2
    # A stretch the page does not hold, written once, is no repeat.
    assert ocr_skip.repeats(page, "echo delta charlie bravo alpha") == 0


def test_a_moved_block_lowers_the_share_in_order() -> None:
    page = "alpha bravo charlie delta echo foxtrot golf hotel"
    moved = "echo foxtrot golf hotel alpha bravo charlie delta"
    assert ocr_skip.in_order(page, page) == 1.0
    assert ocr_skip.in_order(page, moved) == 0.5


def without_the_pasted_sets(tmp_path, monkeypatch) -> None:
    """Stand-ins for the held-out sets, which are under data/ and so not in
    a fresh copy of the repository.
    """
    texts = [t for _, t in ocr_skip.committed_sources()]
    made = [{"id": f"U{n}", "text": texts[n % len(texts)]} for n in range(60)]
    path = tmp_path / "set.json"
    path.write_text(json.dumps(made), encoding="utf-8")
    monkeypatch.setattr(identity_unseen, "set_path", lambda number: path)
    monkeypatch.setattr(identity_unseen, "pasted", lambda author: made[:20])


def test_a_long_cv_has_pages_after_the_first(tmp_path, monkeypatch) -> None:
    without_the_pasted_sets(tmp_path, monkeypatch)
    long = ocr_skip.long_sources()
    assert len(long) >= 20
    pages = [len(ocr_skip.drawn_pages(text, "single")) for _, text in long]
    assert min(pages) >= 2 and max(pages) <= config.OCR_MAX_PAGES


def test_later_pages_are_counted_apart() -> None:
    row = {"id": "long-01", "layout": "single", "lines": 30, "where": "top"}
    kept = {"missing": 0, "gained": 0.0, "repeated": 0}
    rows = [
        {**row, **kept, "page": 1, "skip": False, "marked": False},
        {**row, **kept, "page": 2, "skip": True, "marked": False},
    ]
    got = "\n".join(ocr_skip.long_lines(rows))
    assert "| second and later | 1 | 1 | 1 | 0 | 0 |" in got
    assert "long-01 single page 2" in got


def test_a_page_of_two_columns_holds_twice() -> None:
    """Two columns hold two columns' lines: a page was counted as one."""
    text = "\n".join(f"line {n}" for n in range(200))
    pages = ocr_skip.drawn_pages(text, "double")
    drawn = format_pdf.draw_pages(format_pdf.wrap(text, 40), "double")
    assert len(pages) == len(drawn)
    assert len(pages[0]) == 2 * format_pdf.page_lines("double")


def test_a_page_the_model_fails_is_kept() -> None:
    row = ocr_skip.failed_row(["alpha bravo charlie"] * 10)
    assert row["failed"] and row["skip"] and row["missing"] == 10


def test_a_reading_far_longer_than_the_page_runs_away() -> None:
    drawn = ["alpha bravo charlie"] * 10
    assert not ocr_skip.runaway(drawn, "\n".join(drawn))
    assert ocr_skip.runaway(drawn, "alpha " * 2000)


def test_pages_read_in_halves_are_named() -> None:
    row = {"id": "long-05", "layout": "double", "page": 1, "lines": 40}
    row |= {"failed": False, "missing": 0, "words": 1.0}
    rows = [
        {**row, "halved": True, "own_repeats": 0, "seconds": 96.0},
        {**row, "halved": False, "own_repeats": 3, "seconds": 7.0},
    ]
    got = "\n".join(ocr_skip.halved_lines(rows))
    assert "0 of 40 lines missing, 100% of the words held, 0 stretches" in got
    assert "7 s at most; 1 of them hold" in got


def test_words_held_do_not_ask_for_order() -> None:
    assert ocr_skip.words_held("alpha bravo", "bravo alpha") == 1.0
    assert ocr_skip.words_held("alpha alpha bravo", "alpha bravo") == 2 / 3


SUMMARY = "SUMMARY\nTwenty years in operations work.\n"


def test_a_name_held_as_a_line_is_not_added() -> None:
    """A side column added after the page starts with the top's name."""
    text = SUMMARY + "Jesse Logan\nCONTACT\n"
    assert ocr.repaired("Jesse Logan\n" + SUMMARY, text) == text


def test_a_name_only_a_longer_line_holds_is_added() -> None:
    text = SUMMARY + "jesse.logan@example.com\n"
    got = ocr.repaired("Jesse Logan\n" + SUMMARY, text)
    assert got.startswith("Jesse Logan\nSUMMARY")
