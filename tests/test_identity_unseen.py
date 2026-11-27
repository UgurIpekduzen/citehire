"""The judge of the unseen set, with stand-ins; no cloud call is made."""

import json

import pytest

from eval import identity_unseen as unseen
from src.identity import detect

ENTRY = {
    "id": "U001",
    "text": (
        "Zerrin Kavaklı\nzerrin.kavakli@example.com | 0532 123 45 67\n"
        "Gül Sokak No: 5\nBackend Developer, Acme, 2019 - 2021\n"
        "References\nMurat Aksoy, CTO\n"
    ),
    "name": "Zerrin Kavaklı",
    "email": "zerrin.kavakli@example.com",
    "phone": "0532 123 45 67",
    "address": "Gül Sokak No: 5",
    "dates": ["2019 - 2021"],
    "others": ["Murat Aksoy"],
}


def counted(content: str, status: str = detect.GUESSED) -> dict:
    """Judge a content as if it came out of the guessed path."""
    return unseen.judge(ENTRY, {"guessed": (content, status)})


def test_a_content_left_whole_fails_every_value() -> None:
    got = counted(ENTRY["text"])
    for key in ("name left", "email left", "phone left", "address left"):
        assert got[f"guessed: {key}"] == 1
    assert got["guessed: others left"] == 1
    assert got["guessed: dates lost"] == 0


def test_an_address_left_breaks_an_expectation() -> None:
    assert "guessed: address left" in unseen.failures(counted(ENTRY["text"]))


def test_a_cut_date_is_counted_as_lost() -> None:
    assert counted("nothing")["guessed: dates lost"] == 1


@pytest.mark.parametrize(
    "other", ("Zerrinoglu Ltd", "Zerrins & Sons", "kavakliks")
)
def test_a_word_that_only_starts_like_it(other: str) -> None:
    """ "brings" is not "Brin": only a case ending counts as the name."""
    assert counted(other)["guessed: name left"] == 0


@pytest.mark.parametrize(
    "left", ("KAVAKLI", "Zerrinin projesi", "Zerrinle", "kavakli ekibi")
)
def test_a_name_in_another_spelling_is_seen(left: str) -> None:
    assert counted(left)["guessed: name left"] == 1


def test_a_name_held_back_is_counted_apart() -> None:
    got = counted("Zerrin", detect.UNCERTAIN)
    assert got["guessed: name left, held back"] == 1
    assert got["guessed: name left"] == 0


def test_a_phone_written_another_way_is_seen() -> None:
    assert counted("+90 (532) 123-45-67")["guessed: phone left"] == 1


def test_a_value_not_in_the_text_is_not_judged() -> None:
    entry = {**ENTRY, "phone": "0999 999 99 99"}
    got = unseen.judge(entry, {"guessed": ("999 99 99", detect.GUESSED)})
    assert got["set: phone not as written"] == 1
    assert got["guessed: phone left"] == 0


def test_a_broken_reply_gives_no_cv() -> None:
    assert unseen.entries_of("not json") == []
    assert unseen.entries_of(json.dumps({"cvs": [{"name": "x"}]})) == []


def test_the_request_says_nothing_about_the_rules() -> None:
    """The writer of the set is not told what the separation looks for."""
    words = unseen.PROMPT.lower()
    for word in ("separat", "redact", "detect", "regex", "heading"):
        assert word not in words


def test_a_round_is_run_once(tmp_path, monkeypatch) -> None:
    monkeypatch.setattr(unseen, "RESULTS", tmp_path)
    monkeypatch.setattr(unseen, "WORK", tmp_path)
    unseen.set_path(1).write_text(json.dumps([ENTRY]), encoding="utf-8")
    assert unseen.run(1, lambda text: []) in (0, 1)
    report = unseen.report_path(1).read_text(encoding="utf-8")
    assert "Zerrin" not in report
    assert unseen.run(1, lambda text: []) == 2


@pytest.mark.parametrize(
    "left",
    (
        "zerrinkavakli.example.org",
        "KavakliZerrin",
        "https://x.example/zerrin-kavakli",
        "zkavakli.example.net",
    ),
)
def test_a_name_run_together_is_seen(left: str) -> None:
    """The judge lost sight of these when it took endings only."""
    assert counted(left)["guessed: name left"] == 1


def test_a_pasted_reply_with_fences_is_read(tmp_path, monkeypatch) -> None:
    """A chat window wraps the JSON in marks; two files are numbered on."""
    monkeypatch.setattr(unseen, "WORK", tmp_path)
    reply = "```json\n" + json.dumps({"cvs": [ENTRY]}) + "\n```\n"
    (tmp_path / "gemini-1.json").write_text(reply, encoding="utf-8")
    (tmp_path / "gemini-2.json").write_text(reply, encoding="utf-8")
    got = unseen.pasted("gemini")
    assert [e["id"] for e in got] == ["G001", "G002"]
    assert got[0]["name"] == ENTRY["name"]


def test_a_pasted_set_is_judged_once(tmp_path, monkeypatch) -> None:
    monkeypatch.setattr(unseen, "RESULTS", tmp_path)
    monkeypatch.setattr(unseen, "WORK", tmp_path)
    (tmp_path / "gemini.json").write_text(
        json.dumps({"cvs": [ENTRY]}), encoding="utf-8"
    )
    assert unseen.run("gemini", lambda text: []) in (0, 1)
    assert "Zerrin" not in unseen.report_path("gemini").read_text("utf-8")
    assert unseen.run("gemini", lambda text: []) == 2
