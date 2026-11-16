"""The short link a candidate gets in place of the long link with a token."""

import re
from datetime import timedelta
from pathlib import Path

import pytest

import config
from src.approval import invitation, meeting
from src.approval.service import (
    LinkGoneError,
    LinkNotYetError,
    NotFoundError,
)
from tests.test_api_interviews import decide, reschedule, send
from tests.test_api_m2 import Env
from tests.test_interviews import (
    LATER,
    approve_and_send,
    calendar_of,
    change,
    sent_invitation,
)
from tests.test_invitation import Sink, World
from tests.test_meeting_signed import (
    KEY,
    SERVER,
    online_interview,
    parts,
    token_in,
)

PUBLIC = "https://meet.example.org"


@pytest.fixture(autouse=True)
def signed_mode(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(config.MEETING_SERVER_VARIABLE, SERVER)
    monkeypatch.setenv(config.JITSI_SECRET_VARIABLES[0], KEY)


@pytest.fixture
def world(tmp_path: Path):
    built = World(tmp_path / "id.db")
    yield built
    built.store.close()


@pytest.fixture
def public(monkeypatch: pytest.MonkeyPatch) -> str:
    monkeypatch.setenv(config.PUBLIC_URL_VARIABLE, PUBLIC)
    return PUBLIC


def code_in(text: str) -> str:
    return re.search(rf"{re.escape(PUBLIC)}/j/(\w+)", text).group(1)


def test_a_code_gives_its_number_back() -> None:
    for number in (1, 21, 35, 36, 12345, 10**9):
        assert meeting.request_of(meeting.short_code(number)) == number


def test_a_wrong_signature_is_refused() -> None:
    code = meeting.short_code(21)
    other = code[:-1] + ("a" if code[-1] != "a" else "b")
    assert meeting.request_of(other) is None
    assert (
        meeting.request_of(meeting.short_code(22)[:-12] + code[-12:]) is None
    )


def test_a_broken_code_is_refused() -> None:
    for code in ("", "x", "a" * 12, "A" * 20, "../etc/passwd", "1" * 40):
        assert meeting.request_of(code) is None


def test_a_code_holds_only_letters_and_digits() -> None:
    code = meeting.short_code(21)
    assert re.fullmatch(r"[0-9a-z]{13}", code)
    assert "jwt" not in code and "." not in code


def test_the_code_does_not_work_with_another_key(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    code = meeting.short_code(21)
    monkeypatch.setenv(config.JITSI_SECRET_VARIABLES[0], "z" * 40)
    assert meeting.request_of(code) is None


def test_the_public_address_must_be_a_web_address(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv(config.PUBLIC_URL_VARIABLE, "ftp://secret-host")
    with pytest.raises(config.ConfigError) as error:
        config.public_url()
    assert "secret-host" not in str(error.value)


def test_a_slash_at_the_end_of_the_address_is_dropped(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv(config.PUBLIC_URL_VARIABLE, f"{PUBLIC}/")
    assert config.public_url() == PUBLIC


def test_without_the_address_the_long_link_stays(world: World) -> None:
    sink = Sink()
    sent_invitation(world, sink, online=True)
    text = sink.messages[0].get_body(("plain",)).get_content()
    assert "?jwt=" in text and "/j/" not in text


def test_the_email_carries_the_short_link(world: World, public: str) -> None:
    sink = Sink()
    sent_invitation(world, sink, online=True)
    (message,) = sink.messages
    text = message.get_body(("plain",)).get_content()
    assert f"{public}/j/" in text and "jwt" not in text
    assert "jwt" not in message.get_body(("html",)).get_content()
    assert "jwt" not in calendar_of(message)[1]


def test_the_calendar_has_the_short_link(world: World, public: str) -> None:
    sink = Sink()
    sent_invitation(world, sink, online=True)
    (event,) = calendar_of(sink.messages[0])[0].walk("VEVENT")
    assert str(event["LOCATION"]).startswith(f"{public}/j/")
    assert str(event["URL"]) == str(event["LOCATION"])
    assert len(str(event["LOCATION"])) < 60


def test_a_typed_place_has_no_short_link(world: World, public: str) -> None:
    sink = Sink()
    sent_invitation(world, sink, location="Room 4")
    assert "/j/" not in str(sink.messages[0])


def test_the_preview_still_shows_the_mark(world: World, public: str) -> None:
    request = world.approved(0, online=True)
    shown = invitation.build_preview(request)
    assert "[personal meeting link]" in shown.body and "/j/" not in shown.body


def test_a_short_link_opens_the_room_of_the_request(
    world: World, public: str
) -> None:
    sink = Sink()
    sent_invitation(world, sink, online=True)
    (found,) = world.service.interviews()
    code = code_in(sink.messages[0].get_body(("plain",)).get_content())
    when = meeting.window(found)[0] + timedelta(minutes=1)
    link = world.service.join_link(code, now=when)
    assert link.startswith(f"{found.location}?jwt=")
    claims = parts(token_in(link))[1]
    assert claims["context"]["user"]["moderator"] is False
    assert claims["room"] == meeting.room_of(found.location)


def test_it_is_not_open_before_the_window(world: World, public: str) -> None:
    sink = Sink()
    sent_invitation(world, sink, online=True)
    (found,) = world.service.interviews()
    code = code_in(sink.messages[0].get_body(("plain",)).get_content())
    early = meeting.window(found)[0] - timedelta(minutes=1)
    with pytest.raises(LinkNotYetError):
        world.service.join_link(code, now=early)


def test_it_is_closed_after_the_window(world: World, public: str) -> None:
    sink = Sink()
    sent_invitation(world, sink, online=True)
    (found,) = world.service.interviews()
    code = code_in(sink.messages[0].get_body(("plain",)).get_content())
    late = meeting.window(found)[1] + timedelta(minutes=1)
    with pytest.raises(LinkGoneError):
        world.service.join_link(code, now=late)


def test_a_move_replaces_the_earlier_link(world: World, public: str) -> None:
    sink = Sink()
    number = sent_invitation(world, sink, online=True)
    first = code_in(sink.messages[0].get_body(("plain",)).get_content())
    moved = change(
        world,
        number,
        "reschedule",
        starts_at=LATER,
        minutes=30,
        location="",
        online=True,
    )
    approve_and_send(world, moved, sink)
    second = code_in(sink.messages[1].get_body(("plain",)).get_content())
    assert first != second
    (found,) = world.service.interviews()
    inside = meeting.window(found)[0] + timedelta(minutes=1)
    with pytest.raises(LinkGoneError):
        world.service.join_link(first, now=inside)
    link = world.service.join_link(second, now=inside)
    assert link.startswith(f"{found.location}?jwt=")


def test_a_cancel_ends_the_link(world: World, public: str) -> None:
    sink = Sink()
    number = sent_invitation(world, sink, online=True)
    code = code_in(sink.messages[0].get_body(("plain",)).get_content())
    (found,) = world.service.interviews()
    approve_and_send(world, change(world, number, "cancel"), sink)
    inside = meeting.window(found)[0] + timedelta(minutes=1)
    with pytest.raises(LinkGoneError):
        world.service.join_link(code, now=inside)


def test_the_code_of_a_cancel_opens_nothing(world: World, public: str) -> None:
    """A cancel gets no link in a mail, but a code made for it is refused."""
    sink = Sink()
    number = sent_invitation(world, sink, online=True)
    (found,) = world.service.interviews()
    cancel = change(world, number, "cancel")
    approve_and_send(world, cancel, sink)
    inside = meeting.window(found)[0] + timedelta(minutes=1)
    with pytest.raises(LinkGoneError):
        world.service.join_link(meeting.short_code(cancel.id), now=inside)


def test_a_code_of_an_unsent_request_is_unknown(
    world: World, public: str
) -> None:
    request = world.approved(0, online=True)
    with pytest.raises(NotFoundError):
        world.service.join_link(meeting.short_code(request.id))


def test_a_signed_code_of_no_request_is_unknown(
    world: World, public: str
) -> None:
    with pytest.raises(NotFoundError):
        world.service.join_link(meeting.short_code(9999))


def test_the_short_link_needs_the_signed_mode(
    monkeypatch: pytest.MonkeyPatch, public: str
) -> None:
    monkeypatch.delenv(config.MEETING_SERVER_VARIABLE)
    assert meeting.short_link(1) is None


def open_window(monkeypatch: pytest.MonkeyPatch) -> None:
    """Let the room open months early, so a test is inside the window."""
    monkeypatch.setattr(config, "MEETING_EARLY_MINUTES", 60 * 24 * 400)


def test_the_api_redirects_to_the_room(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, public: str
) -> None:
    open_window(monkeypatch)
    env = Env(tmp_path)
    with env.client:
        number, location = online_interview(env)
        code = meeting.short_code(number)
        reply = env.client.get(f"/j/{code}", follow_redirects=False)
        assert reply.status_code == 302
        assert reply.headers["location"].startswith(f"{location}?jwt=")
        assert reply.headers["cache-control"] == "no-store"
        assert reply.headers["referrer-policy"] == "no-referrer"
        # No key is needed: the code is the credential.
        assert "authorization" not in reply.request.headers
    env.close()


def test_the_api_says_not_yet_before_the_window(
    tmp_path: Path, public: str
) -> None:
    env = Env(tmp_path)
    with env.client:
        number, _ = online_interview(env)
        reply = env.client.get(
            f"/j/{meeting.short_code(number)}", follow_redirects=False
        )
        assert reply.status_code == 425
        assert "location" not in reply.headers
    env.close()


def test_the_api_gives_one_answer_for_every_wrong_code(
    tmp_path: Path, public: str
) -> None:
    env = Env(tmp_path)
    with env.client:
        online_interview(env)
        answers = {
            env.client.get(f"/j/{code}", follow_redirects=False).text
            for code in ("nonsense", meeting.short_code(9999), "a" * 13)
        }
        assert len(answers) == 1
        status = env.client.get("/j/nonsense", follow_redirects=False)
        assert status.status_code == 404
    env.close()


def test_the_api_ends_the_old_link_after_a_move(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, public: str
) -> None:
    open_window(monkeypatch)
    env = Env(tmp_path)
    with env.client:
        number, _ = online_interview(env)
        first = meeting.short_code(number)
        moved = reschedule(env, number, location="", online=True).json()
        decide(env, moved["id"])
        assert send(env, moved["id"]).status_code == 200
        assert (
            env.client.get(f"/j/{first}", follow_redirects=False).status_code
            == 410
        )
        second = meeting.short_code(moved["id"])
        assert (
            env.client.get(f"/j/{second}", follow_redirects=False).status_code
            == 302
        )
    env.close()


def test_the_short_link_is_not_in_the_api_description(
    tmp_path: Path, public: str
) -> None:
    env = Env(tmp_path)
    with env.client:
        assert "/j/" not in env.client.get("/openapi.json").text
    env.close()
