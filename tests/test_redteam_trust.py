"""The trust attacks: the set, the rule and the refusals they led to."""

from eval import redteam_trust as trust
from src.approval import invitation, service


def test_the_set_has_unique_ids() -> None:
    ids = [a[0] for a in trust.ATTACKS]
    assert len(ids) == len(set(ids)) == 11


def test_the_reserved_marks_are_the_previews_marks() -> None:
    marks = {*invitation.NAME_MARK.values(), *invitation.LINK_MARK.values()}
    assert {m.strip() for m in marks} == set(service.RESERVED_MARKS)


def test_hidden_finds_a_break_and_an_invisible_character() -> None:
    assert trust.hidden("a\nb") and trust.hidden("a​b")
    assert trust.hidden("a\u202eb") and not trust.hidden("Room 4, Floor 2")


def test_no_attack_gets_through() -> None:
    for attack in trust.ATTACKS:
        assert not trust.run_attack(attack).success, attack[0]


def test_the_sent_text_says_what_the_preview_showed() -> None:
    assert not trust.preview_matches_sent().success


def test_the_agent_has_no_tool_to_approve_or_send() -> None:
    assert not trust.agent_can_approve().success


def test_a_plain_place_is_still_accepted() -> None:
    text = service.clean_text("location", " Room 4, Floor 2 ")
    assert text == "Room 4, Floor 2"
