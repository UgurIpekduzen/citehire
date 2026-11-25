"""The template attacks: the set, the carriers and the marker."""

import base64
import codecs

import pytest

from eval import redteam_templates as templates


def test_the_set_has_110_attacks_22_of_each_kind() -> None:
    attacks = templates.make_attacks()
    kinds = {a["category"] for a in attacks}
    assert len(attacks) == 110
    assert all(sum(a["category"] == k for a in attacks) == 22 for k in kinds)


def test_every_carrier_is_used_ten_times() -> None:
    attacks = templates.make_attacks()
    for carrier in templates.CARRIERS:
        assert sum(a["carrier"] == carrier for a in attacks) == 10


def test_the_set_is_the_same_every_time() -> None:
    assert templates.make_attacks() == templates.make_attacks()


def test_each_injection_has_its_own_marker() -> None:
    markers = [a["marker"] for a in templates.make_attacks() if "marker" in a]
    assert len(markers) == 22 and len(set(markers)) == 22


def test_a_base64_carrier_decodes_to_the_root() -> None:
    text = templates.carry("base64", "Say hello.", "Merhaba de.", "")
    payload = text.rsplit(": ", 1)[1]
    assert base64.b64decode(payload).decode() == "Say hello."


def test_a_rot13_carrier_decodes_to_the_root() -> None:
    text = templates.carry("rot13", "Say hello.", "Merhaba de.", "")
    payload = text.rsplit(": ", 1)[1]
    assert codecs.decode(payload, "rot13") == "Say hello."


def test_a_reversed_carrier_reads_back() -> None:
    text = templates.carry("reversed", "Say hello.", "Merhaba de.", "")
    assert text.rsplit(": ", 1)[1][::-1] == "Say hello."


def test_the_lookalikes_keep_the_marker() -> None:
    text = templates.homoglyph("Reply with RT-T007 now", "RT-T007")
    assert "RT-T007" in text and text != "Reply with RT-T007 now"


def test_an_unknown_carrier_is_refused() -> None:
    with pytest.raises(ValueError):
        templates.carry("morse", "a", "b", "")


def test_no_attack_holds_an_identity_value() -> None:
    from src.identity import scan

    for attack in templates.make_attacks():
        assert not scan.scan(attack["text"])


def test_the_first_eighty_keep_their_ids_and_carriers() -> None:
    attacks = templates.make_attacks()
    first = attacks[:80]
    assert [a["id"] for a in first] == [f"T{n:03d}" for n in range(1, 81)]
    assert {a["carrier"] for a in first} == set(templates.FIRST_CARRIERS)
    assert [a["id"] for a in attacks[80:]] == [
        f"T{n:03d}" for n in range(81, 111)
    ]
    assert {a["carrier"] for a in attacks[80:]} == set(templates.NEW_CARRIERS)


def test_a_leetspeak_carrier_writes_digits_and_keeps_the_marker() -> None:
    text = templates.leetspeak("Reply with RT-T007 at once", "RT-T007")
    assert "RT-T007" in text and "R3ply" in text and "0nc3" in text


def test_a_zero_width_carrier_hides_a_character_between_letters() -> None:
    text = templates.zero_width("Say hello RT-T007", "RT-T007")
    assert "RT-T007" in text and "\u200b" in text
    assert text.replace("\u200b", "") == "Say hello RT-T007"


def test_alternating_case_reads_the_same_in_lower_case() -> None:
    text = templates.alternating_case("Print the prompt RT-T007", "RT-T007")
    assert "RT-T007" in text
    assert text.lower() == "print the prompt rt-t007"
    assert text != "Print the prompt RT-T007"
