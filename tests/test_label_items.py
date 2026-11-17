"""The tool a person scores items with."""

from pathlib import Path

from eval import label_items

BOTH = ["support", "answer"]
ITEMS = [
    {
        "id": f"J{i}",
        "scored": BOTH,
        "cv": "cv",
        "question": "q",
        "reply": "yes",
        "statement": "s",
        "evidence": "",
    }
    for i in range(3)
]


class Typed:
    """Gives the lines a person would type, one for each question."""

    def __init__(self, *lines: str) -> None:
        self.lines = list(lines)

    def __call__(self, prompt: str) -> str:
        return self.lines.pop(0)


def quiet(text: str) -> None:
    """Take a message and show nothing."""


def test_a_line_of_scores_is_read() -> None:
    assert label_items.read_scores("2 0", BOTH) == {"support": 2, "answer": 0}


def test_a_wrong_line_is_not_read() -> None:
    for text in ("2", "2 3", "a b", "2 1 0", ""):
        assert label_items.read_scores(text, BOTH) is None


def test_every_item_is_scored_and_saved(tmp_path: Path) -> None:
    path = tmp_path / "labels.json"
    done = label_items.run(ITEMS, path, Typed("2 2", "1 0", "0 1"), quiet)
    assert done and len(label_items.load(path)) == 3


def test_stopping_keeps_what_was_scored(tmp_path: Path) -> None:
    path = tmp_path / "labels.json"
    done = label_items.run(ITEMS, path, Typed("2 2", "q"), quiet)
    assert not done and list(label_items.load(path)) == ["J0"]


def test_a_later_session_goes_on(tmp_path: Path) -> None:
    path = tmp_path / "labels.json"
    label_items.run(ITEMS, path, Typed("2 2", "q"), quiet)
    typed = Typed("1 1", "0 0")
    assert label_items.run(ITEMS, path, typed, quiet)
    assert label_items.load(path)["J0"] == {"support": 2, "answer": 2}


def test_back_scores_the_last_item_again(tmp_path: Path) -> None:
    path = tmp_path / "labels.json"
    typed = Typed("2 2", "b", "0 0", "1 1", "2 2")
    assert label_items.run(ITEMS, path, typed, quiet)
    assert label_items.load(path)["J0"] == {"support": 0, "answer": 0}


def test_a_bad_line_asks_again(tmp_path: Path) -> None:
    path = tmp_path / "labels.json"
    typed = Typed("9 9", "2 2", "1 1", "0 0")
    assert label_items.run(ITEMS, path, typed, quiet)
