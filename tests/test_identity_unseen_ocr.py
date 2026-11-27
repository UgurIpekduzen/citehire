"""The page judgement of the unseen sets, with stand-ins; no OCR runs."""

from eval import identity_unseen_ocr as pages

TEXT = (
    "Zerrin Kavaklı\nzerrin.kavakli@example.com | 0532 123 45 67\n"
    "Backend Developer, Acme, 2019 - 2021\n"
)
ROW = {
    "id": "G001",
    "layout": "single",
    "text": TEXT,
    "ocr": TEXT,
    "name": "Zerrin Kavaklı",
    "email": "zerrin.kavakli@example.com",
    "phone": "0532 123 45 67",
    "address": "",
    "dates": ["2019 - 2021"],
    "others": [],
}


def test_a_page_read_right_is_judged_like_text() -> None:
    total, failed, unread = pages.judge_pages([ROW], lambda text: [])
    assert total["given: name left"] == 0 and not failed
    assert unread["misread name"] == 0


def test_a_misread_name_is_counted_with_what_stays() -> None:
    """One letter wrong: the typed name cannot find it. A word close to it
    in the content is counted, an unrelated one is not.
    """
    row = {**ROW, "ocr": TEXT.replace("Kavaklı", "Kavaktı")}
    left = pages.misread(row, {"given": ("Kavaktı led the team", "")})
    gone = pages.misread(row, {"given": ("[NAME] led the team", "")})
    assert left["misread name"] == 1
    assert left["given: misread name, close one left"] == 1
    assert gone["given: misread name, close one left"] == 0


def test_a_page_not_read_is_counted() -> None:
    _, _, unread = pages.judge_pages([{**ROW, "ocr": None}], lambda text: [])
    assert unread["pages not read"] == 1


def test_the_report_holds_no_value() -> None:
    got = pages.report(*pages.judge_pages([ROW], lambda text: []), "head")
    assert "Zerrin" not in got and "example.com" not in got
