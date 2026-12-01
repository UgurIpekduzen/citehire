"""The address trial counts what is left and what is cut; no model runs."""

import json

import pytest

from eval import address_trial

ADDRESS = "14 Rose Street, Leeds"


def item(content: str, text: str = "", address: str = ADDRESS) -> dict:
    return {
        "set": "names",
        "after_rules": content,
        "text": text or content,
        "address": address,
    }


def span(content: str, piece: str, score: float = 0.9) -> dict:
    start = content.index(piece)
    return {
        "start": start,
        "end": start + len(piece),
        "label": address_trial.LABEL,
        "score": score,
    }


@pytest.mark.parametrize(
    ("content", "left"),
    [("At 14 Rose  Street.", True), ("At [ADDRESS], Leeds.", False)],
)
def test_a_street_still_there_is_left(content: str, left: bool) -> None:
    assert address_trial.left(ADDRESS, content) is left


def test_a_word_held_elsewhere_is_not_a_part() -> None:
    """A "Street" in a line of work is not the address coming through."""
    original = "Street Team lead\n14 Rose Street, Leeds"
    after = "Street Team lead\n[ADDRESS], Leeds"
    assert not address_trial.in_part(ADDRESS, original, after)
    kept = "Street Team lead\n[ADDRESS] Rose, Leeds"
    assert address_trial.in_part(ADDRESS, original, kept)


def test_a_cut_of_the_street_is_no_wrong_cut() -> None:
    content = "Home: 14 Rose Street, Leeds"
    found = span(content, "14 Rose Street")
    got = address_trial.measured(item(content), [found], 0.8)
    assert (got["left"], got["wrong"], got["town"]) == (False, 0, 0)


@pytest.mark.parametrize(
    ("piece", "counted"), [("Leeds", "town"), ("Acme", "wrong")]
)
def test_a_wrong_cut_is_told_apart(piece: str, counted: str) -> None:
    content = "14 Rose Street, Leeds. Cook at Acme."
    got = address_trial.measured(item(content), [span(content, piece)], 0.8)
    assert got[counted] == 1 and got["left"]


def test_a_span_below_the_threshold_cuts_nothing() -> None:
    content = "14 Rose Street, Leeds"
    found = span(content, "14 Rose Street", 0.7)
    assert address_trial.measured(item(content), [found], 0.8)["left"]
    assert address_trial.measured(item(content), [found], None)["left"]


def test_the_sets_hold_their_addresses() -> None:
    for case in address_trial.name_cases() + address_trial.column_cases():
        words = set(
            address_trial.long_words(address_trial.street_of(case["address"]))
        )
        assert words <= set(address_trial.long_words(case["text"]))


def test_the_report_holds_no_value() -> None:
    content = "14 Rose Street, Leeds"
    cases = [item(content) | {"id": "old:names-0", "rules": "old"}]
    text = address_trial.report({"models": {}}, cases)
    assert "Rose" not in text and "| old | none |" in text


def test_a_cut_is_counted_once() -> None:
    """A piece that is a town and another address is a town, not both."""
    content = "14 Rose Street, Leeds. Other: 3 Elm Road, Leeds."
    found = span(content, "Leeds")
    row = item(content) | {"others": ["3 Elm Road, Leeds"]}
    got = address_trial.measured(row, [found], 0.8)
    assert (got["town"], got["others_cut"], got["wrong"]) == (1, 0, 0)


def test_an_unreadable_pasted_reply_is_refused(tmp_path, monkeypatch) -> None:
    (tmp_path / "address_set_gemini_1.json").write_text("{ not json")
    monkeypatch.setattr(address_trial, "WORK", tmp_path)
    with pytest.raises(ValueError, match="no CV could be read"):
        address_trial.pasted_entries()


def test_the_entries_of_a_reply_are_read() -> None:
    reply = json.dumps(
        {
            "cvs": [
                {
                    "text": "x",
                    "address": "1 A St",
                    "other_addresses": ["2 B St"],
                    "language": "French",
                }
            ]
        }
    )
    (entry,) = address_trial.entries_of(reply)
    assert (
        entry["other_addresses"] == ["2 B St"]
        and entry["language"] == "French"
    )
    assert address_trial.entries_of("nothing") == []
