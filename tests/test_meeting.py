"""Online meeting addresses: one for each invitation and move."""

from datetime import timedelta
from pathlib import Path

import pytest

import config
from eval import identity_cases
from src.approval import invitation, meeting
from src.approval.service import ApprovalError
from tests.slots import workday
from tests.test_api_interviews import reschedule, sent_interview
from tests.test_api_m2 import Env, invite
from tests.test_interviews import (
    LATER,
    approve_and_send,
    calendar_of,
    change,
    sent_invitation,
)
from tests.test_invitation import Sink, World


@pytest.fixture
def world(tmp_path: Path):
    built = World(tmp_path / "id.db")
    yield built
    built.store.close()


def body_of(message) -> str:
    return message.get_body(("plain",)).get_content()


def test_an_address_is_the_host_and_a_long_random_room() -> None:
    address = meeting.new_address()
    host, _, room = address.rpartition("/")
    assert host == config.MEETING_HOST and len(room) >= 16
    assert room.replace("-", "").replace("_", "").isalnum()
    assert meeting.is_link(address) and meeting.is_ours(address)


def test_addresses_do_not_repeat() -> None:
    assert len({meeting.new_address() for _ in range(500)}) == 500


def test_a_typed_place_is_not_a_link() -> None:
    assert not meeting.is_link("Room 4")
    assert not meeting.is_link("see https://x.example/a b")
    assert meeting.is_link(" https://meet.example/room ")
    assert not meeting.is_ours("https://other.example/abc")


def test_an_online_invitation_gets_an_address(world: World) -> None:
    request = world.approved(0, online=True)
    assert meeting.is_ours(request.location)


def test_two_invitations_do_not_share_an_address(world: World) -> None:
    first = world.approved(0, online=True)
    second = world.approved(1, online=True)
    assert first.location != second.location


def test_the_address_holds_nothing_of_the_candidate(world: World) -> None:
    request = world.approved(0, online=True)
    case = world.cases[0]
    for value in (case.name, case.email, *case.phones, request.pseudonym):
        assert value.lower() not in request.location.lower()
    first = case.name.split()[0].lower()
    assert first not in request.location.lower().rpartition("/")[2]


def test_without_online_or_a_place_there_is_no_place(world: World) -> None:
    assert world.approved(0).location == ""


def test_a_typed_place_wins_over_online(world: World) -> None:
    request = world.approved(0, location="Room 4", online=True)
    assert request.location == "Room 4"


def test_a_typed_link_is_still_scanned_as_identity(world: World) -> None:
    with pytest.raises(ApprovalError, match="identity"):
        world.approved(0, location="https://linkedin.com/in/someone")


def test_the_email_and_calendar_carry_the_address(world: World) -> None:
    request = world.approved(0, online=True)
    sink = Sink()
    invitation.send_invitation(world.service, request.id, sink)
    (message,) = sink.messages
    body = body_of(message)
    assert f"Online meeting: {request.location}" in body
    assert "please do not share it" in body
    (event,) = calendar_of(message)[0].walk("VEVENT")
    assert str(event["LOCATION"]) == request.location
    assert str(event["URL"]) == request.location


def test_the_turkish_email_names_the_address(world: World) -> None:
    request = world.approved(0, online=True, language="tr")
    sink = Sink()
    invitation.send_invitation(world.service, request.id, sink)
    body = body_of(sink.messages[0])
    assert f"Çevrimiçi görüşme: {request.location}" in body
    assert "paylaşmayın" in body


def test_a_typed_place_has_no_url_property(world: World) -> None:
    sink = Sink()
    sent_invitation(world, sink, location="Room 4")
    (event,) = calendar_of(sink.messages[0])[0].walk("VEVENT")
    assert "URL" not in event and str(event["LOCATION"]) == "Room 4"


def test_the_preview_shows_the_address(world: World) -> None:
    request = world.approved(0, online=True)
    shown = invitation.build_preview(request)
    assert request.location in shown.body


def test_a_move_gets_a_new_address_and_drops_the_old(world: World) -> None:
    sink = Sink()
    number = sent_invitation(world, sink, online=True)
    (first,) = world.service.interviews()
    sink.messages.clear()
    moved = change(
        world,
        number,
        "reschedule",
        starts_at=LATER,
        minutes=30,
        location="",
        online=True,
    )
    assert meeting.is_ours(moved.location)
    assert moved.location != first.location
    approve_and_send(world, moved, sink)
    (message,) = sink.messages
    body = body_of(message)
    assert moved.location in body and first.location not in body
    assert "earlier one does not work" in body
    (event,) = calendar_of(message)[0].walk("VEVENT")
    assert str(event["UID"]) == f"approval-{number}@citehire.local"
    assert int(event["SEQUENCE"]) == 1
    assert first.location not in str(event.to_ical(), "utf-8")


def test_a_form_that_sends_the_old_address_back_gets_a_new_one(
    world: World,
) -> None:
    number = sent_invitation(world, Sink(), online=True)
    (first,) = world.service.interviews()
    moved = change(
        world,
        number,
        "reschedule",
        starts_at=LATER,
        minutes=45,
        location=first.location,
        online=True,
    )
    assert meeting.is_ours(moved.location) and moved.location != first.location


def test_a_move_with_a_typed_place_has_no_address(world: World) -> None:
    number = sent_invitation(world, Sink(), online=True)
    moved = change(
        world,
        number,
        "reschedule",
        starts_at=LATER,
        minutes=45,
        location="Room 4",
        online=True,
    )
    assert moved.location == "Room 4"


def test_an_address_alone_can_be_renewed_at_the_same_time(
    world: World,
) -> None:
    number = sent_invitation(world, Sink(), online=True)
    (first,) = world.service.interviews()
    start = world.slot() - timedelta(days=7)
    again = change(
        world,
        number,
        "reschedule",
        starts_at=start,
        minutes=60,
        location="",
        online=True,
    )
    assert again.location != first.location


def test_a_cancel_carries_no_address(world: World) -> None:
    sink = Sink()
    number = sent_invitation(world, sink, online=True)
    (first,) = world.service.interviews()
    sink.messages.clear()
    cancelled = change(world, number, "cancel")
    approve_and_send(world, cancelled, sink)
    (message,) = sink.messages
    assert first.location not in str(message)
    (event,) = calendar_of(message, "CANCEL")[0].walk("VEVENT")
    assert "LOCATION" not in event and "URL" not in event


def test_the_api_makes_an_address_unless_a_place_is_typed(
    tmp_path: Path,
) -> None:
    env = Env(tmp_path)
    case = identity_cases.make_case("classic", identity_cases.SEED)
    with env.client:
        pseudonym = env.client.post("/cvs", json={"text": case.text}).json()[
            "pseudonym"
        ]
        made = {}
        # One day, three hours that are apart: one recruiter, no clash.
        for hour, extra in (
            (10, {}),
            (14, {"online": False}),
            (16, {"location": "Room 4"}),
        ):
            body = {"location": "", "starts_at": workday(7, hour).isoformat()}
            reply = invite(env, pseudonym, **{**body, **extra})
            assert reply.status_code == 200, reply.text
            made[hour] = reply.json()["location"]
    assert made[10].startswith(config.MEETING_HOST + "/")
    assert made[14] == "" and made[16] == "Room 4"
    env.close()


def test_the_api_move_gets_a_new_address(tmp_path: Path) -> None:
    env = Env(tmp_path)
    with env.client:
        number, _ = sent_interview(env)
        moved = reschedule(env, number, location="").json()
        assert moved["location"].startswith(config.MEETING_HOST + "/")
    env.close()


def test_a_public_address_has_no_html_part(world: World) -> None:
    sink = Sink()
    sent_invitation(world, sink, online=True)
    assert sink.messages[0].get_body(("html",)) is None
