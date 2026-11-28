"""How a page's skip is judged; no OCR runs."""

from eval import format_pdf, ocr_skip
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
