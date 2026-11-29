"""How a part written twice is counted; no OCR runs."""

import config
from eval import ocr_repeat, ocr_skip

PAGE = " ".join(f"word{n}" for n in range(40))


def test_a_page_read_once_holds_nothing_twice() -> None:
    got = ocr_repeat.counted(PAGE, PAGE)
    assert got["again"] == 0 and got["stretches"] == 0


def test_a_part_written_again_is_counted() -> None:
    part = " ".join(f"word{n}" for n in range(12))
    got = ocr_repeat.counted(PAGE, f"{PAGE} {part}")
    assert got["again"] == 12 and got["invented"] == 0
    assert ocr_repeat.twice({**got, "failed": False})


def test_an_invented_word_is_not_written_again() -> None:
    got = ocr_repeat.counted(PAGE, f"{PAGE} nowhere")
    assert got["again"] == 0 and got["invented"] == 1


def test_a_few_words_more_do_not_count() -> None:
    got = ocr_repeat.counted(PAGE, f"{PAGE} word1 word2")
    assert not ocr_repeat.twice({**got, "failed": False})


def test_the_report_holds_no_text(tmp_path, monkeypatch) -> None:
    monkeypatch.setattr(ocr_repeat, "TRIALS_PATH", tmp_path / "none.json")
    row = {"set": "long", "id": "x", "layout": "double", "page": 1}
    row |= {"failed": False, "halved": False, "text": "secretword"}
    row |= ocr_repeat.counted(PAGE, f"{PAGE} {PAGE}")
    got = ocr_repeat.report([row])
    assert "secretword" not in got and "| x double 1 | 40 | 80 |" in got


def duties(text: str) -> list[str]:
    return [line for line in text.splitlines() if line.startswith("- ")]


def test_duty_lines_that_differ_never_come_back() -> None:
    for seed in range(ocr_repeat.PEOPLE):
        got = duties(ocr_repeat.one_person(seed, recur=False))
        assert len(got) == len(set(got)) and len(got) >= 36


def test_recurring_duty_lines_are_a_few() -> None:
    got = duties(ocr_repeat.one_person(1, recur=True))
    assert len(set(got)) <= ocr_repeat.RECURRING_LINES < len(got)


def test_a_made_up_long_cv_fits_the_application(monkeypatch) -> None:
    # The trials take only committed texts; the held-out sets are under data/.
    monkeypatch.setattr(ocr_skip, "sources", ocr_skip.committed_sources)
    for name, key, layout, text in ocr_repeat.trial_sources():
        pages = ocr_skip.drawn_pages(text, layout)
        assert len(pages) <= config.OCR_MAX_PAGES, (name, key, layout)
