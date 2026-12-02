"""The degraded pages are drawn and counted right; no model runs."""

from PIL import Image, ImageDraw

from eval import ocr_degraded as degraded


def test_every_case_is_drawn_once() -> None:
    cases = degraded.cases()
    assert len(cases) == len(set(cases))
    two = {c for c in cases if c[1] in degraded.TWO_COLUMN_ONLY}
    assert all(layout != "single" for layout, _, _ in two)


def test_a_fault_changes_the_page() -> None:
    page = Image.new("RGB", (1240, 400), "white")
    ImageDraw.Draw(page).line([(50, 20), (50, 380)], fill="black", width=5)
    for condition in ("tilt3", "noisy", "rule", "shade"):
        out = degraded.degrade(page.copy(), "double", condition, 0)
        assert out.tobytes() != page.tobytes(), condition
    same = degraded.degrade(page.copy(), "double", "clean", 0)
    assert same.tobytes() == page.tobytes()


def test_a_footer_adds_its_words_to_the_drawn_text() -> None:
    plain = degraded.document("single", "clean", 0)
    footed = degraded.document("single", "footer", 0)
    assert "CV page 1" in footed["drawn"]
    assert "CV page" not in plain["drawn"]


def test_the_side_column_holds_the_identity_whole() -> None:
    who = degraded.person(0)
    column = degraded.side_column(who)
    width = degraded.ocr_columns.SIDE_WIDTH
    assert all(len(line) <= width for line in column)
    assert who["email"] in column


def test_a_text_read_exactly_leaves_no_value() -> None:
    doc = degraded.document("single", "clean", 1)
    row = {
        "layout": "single",
        "condition": "clean",
        "who": doc["who"],
        "drawn": doc["drawn"],
        "ocr": doc["drawn"],
    }
    counts = degraded.identity_counts([row])[("single", "clean")]
    assert counts["given: email left"] == 0
    assert counts["given: phone left"] == 0
    assert counts["cvs read"] == 1
