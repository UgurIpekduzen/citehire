"""The layouts the column trial draws, and what it counts; no OCR runs."""

import pytest

import config
from eval import ocr_columns, ocr_repeat, ocr_skip

TEXT = ocr_repeat.one_person(1, recur=True)


# These two keep one duty line a job on purpose (`beside_rows`).
SHORTENED = ("timeline", "labels")


def test_every_layout_draws_the_jobs() -> None:
    for layout in ocr_columns.LAYOUTS:
        pages = ocr_columns.drawn(TEXT, layout)
        words = " ".join(page for _, page in pages)
        assert "EXPERIENCE" in words, layout
        assert len(pages) <= config.OCR_MAX_PAGES, layout


def test_every_duty_line_is_drawn_once_a_time() -> None:
    """A layout that dropped lines would read as the model losing them."""
    duties = sum(line.startswith("- ") for line in TEXT.splitlines())
    for layout in ocr_columns.LAYOUTS:
        if layout in SHORTENED:
            continue
        words = "\n".join(p for _, p in ocr_columns.drawn(TEXT, layout))
        assert words.count("- ") >= duties, layout


def test_two_columns_stand_where_they_are_drawn() -> None:
    assert ocr_columns.has_two("double", 3)
    assert ocr_columns.has_two("headed", 1)
    assert ocr_columns.has_two("headed", 2)
    assert not ocr_columns.has_two("sidebar", 2)
    assert not ocr_columns.has_two("dated", 1)


def test_added_and_lost_duty_lines_are_counted() -> None:
    one = "- Planned billing reports for the finance team"
    two = "- Tested backup jobs for the finance team"
    assert ocr_columns.duty_lines(one, f"{one}\n{one}") == (1, 0)
    assert ocr_columns.duty_lines(f"{one}\n{two}", one) == (0, 1)


def test_a_mark_on_a_whole_page_is_counted() -> None:
    row = {"layout": "double", "failed": False, "halved": False}
    row |= {"marked": True, "lacked": False, "gained": 0.0, "repeated": 0}
    row |= {"twice": False, "held": 1.0, "order": 1.0}
    got = ocr_columns.mark_lines([row])
    assert "| double | 1 | 0 | 0 | 1 | 1 | 0 | 0 | 0 | 0 |" in "\n".join(got)


def test_the_report_holds_no_text(tmp_path, monkeypatch) -> None:
    monkeypatch.setattr(ocr_columns, "MARKS_PATH", tmp_path / "none.json")
    monkeypatch.setattr(ocr_columns, "THREE_PATH", tmp_path / "no.json")
    monkeypatch.setattr(ocr_columns, "APART_PATH", tmp_path / "apart.json")
    found = [{"layout": "double", "page": 1, "found": True, "blank": False}]
    row = {"layout": "headed", "found": True, "drawn": "secretword here"}
    row |= {"whole": "secretword", "columns": "secretword here"}
    row |= {"halved": False, "unanswered": False}
    got = ocr_columns.report(found, [row])
    assert "secretword" not in got and "| headed | columns | 1 | 0 |" in got


def test_the_header_runs_across_the_columns() -> None:
    """Else the layout tries nothing that two columns do not."""
    first = ocr_columns.pages_of("x", TEXT, "headed")[0]
    assert ocr_columns.columns_of(first["png"]).header > 0
    assert len(ocr_columns.ocr.column_pieces(first["png"])) == 3


def test_three_columns_hold_the_whole_cv() -> None:
    pages = ocr_columns.drawn(TEXT, "three")
    words = " ".join(page for _, page in pages).split()
    assert "EXPERIENCE" in words and len(pages) <= config.OCR_MAX_PAGES


def test_three_columns_are_read_in_three() -> None:
    first = ocr_columns.pages_of("x", TEXT, "three")[0]
    assert len(ocr_columns.ocr.column_pieces(first["png"])) == 3
    assert len(ocr_columns.one_cut(first["png"])) == 2


@pytest.mark.parametrize("layout", ["timeline", "labels", "dated"])
def test_a_column_beside_its_rows_is_not_cut(layout: str) -> None:
    for page in ocr_columns.pages_of("x", TEXT, layout):
        assert len(ocr_columns.ocr.column_pieces(page["png"])) == 1


@pytest.mark.parametrize("layout", ["timeline", "labels"])
def test_the_layout_has_a_narrow_column_to_read(layout: str) -> None:
    """Else the layout tries nothing."""
    first = ocr_columns.pages_of("x", TEXT, layout)[0]
    assert ocr_columns.ocr.narrow_column(first["png"]) is not None


def test_the_long_set_has_two_columns_only(monkeypatch) -> None:
    """The held-out texts are not in the repository."""
    monkeypatch.setattr(ocr_skip, "sources", ocr_skip.committed_sources)
    names = {name for name, _, _ in ocr_columns.long_documents()}
    assert ocr_repeat.SETS[0] not in names
    assert {ocr_repeat.RECUR, ocr_repeat.DIFFER, ocr_repeat.TWICE} <= names


def test_an_unanswered_page_is_counted() -> None:
    line = "- Planned billing reports for the finance team"
    pages = [(line, None, True), (line, f"{line}\n{line}", False)]
    row = ocr_columns.long_row("whole", pages)
    assert row.startswith("| whole | 2 | 1 | 1 | 0 | 1 (1) | 0 (0) |")


def refuse(*_args):
    """Stand for a page the model gives no answer to."""
    raise ocr_columns.ocr.OcrError("no answer")


def test_a_page_read_gives_up_without_text(monkeypatch) -> None:
    monkeypatch.setattr(ocr_columns.ocr, "column_pieces", lambda _: [b""])
    monkeypatch.setattr(ocr_columns.ocr, "read_page_image", refuse)
    got = ocr_columns.apart_page(str, b"")
    assert got == {"found": False, "halved": True, "text": None}
