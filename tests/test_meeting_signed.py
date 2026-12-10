"""Rooms on our own meeting server and the tokens that open them."""

import base64
import hashlib
import hmac
import json
import re
from dataclasses import replace
from datetime import datetime, timedelta
from pathlib import Path

import pytest

import config
from eval import identity_cases
from src.approval import invitation, meeting
from src.approval.service import NotFoundError, StateError
from tests.test_api_interviews import decide, send
from tests.test_api_m2 import AUTH, Env, invite
from tests.test_interviews import (
    LATER,
    approve_and_send,
    calendar_of,
    change,
    sent_invitation,
)
from tests.test_invitation import Sink, World

SERVER = "https://127.0.0.1:8443"
KEY = "k" * 40


@pytest.fixture(autouse=True)
def signed_mode(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(config.MEETING_SERVER_VARIABLE, SERVER)
    monkeypatch.setenv(config.JITSI_SECRET_VARIABLES[0], KEY)


@pytest.fixture
def world(tmp_path: Path):
    built = World(tmp_path / "id.db")
    yield built
    built.store.close()


def read(text: str) -> dict:
    return json.loads(base64.urlsafe_b64decode(text + "=" * (-len(text) % 4)))


def parts(token: str) -> tuple[dict, dict, str]:
    head, body, signature = token.split(".")
    return read(head), read(body), signature


def token_in(text: str) -> str:
    return text.split("?jwt=")[1].split()[0].split("#")[0]


def test_a_signed_address_names_the_kind_and_has_random_letters() -> None:
    address = meeting.new_address("technical interview")
    host, _, room = address.rpartition("/")
    assert host == SERVER
    assert re.fullmatch(r"technical-interview-[a-z]{12}", room)
    assert re.fullmatch(
        r"interview-[a-z]{12}", meeting.new_address().rpartition("/")[2]
    )
    assert meeting.on_server(address) and meeting.signed()


def test_two_signed_addresses_do_not_repeat() -> None:
    assert (
        len({meeting.new_address("first interview") for _ in range(500)})
        == 500
    )


def test_the_room_of_an_invitation_is_named_by_its_kind(world: World) -> None:
    first = world.approved(0, online=True)
    technical = world.approved(1, online=True, reason="technical interview")
    assert meeting.room_of(first.location).startswith("first-interview-")
    assert meeting.room_of(technical.location).startswith(
        "technical-interview-"
    )


def test_the_server_setting_must_be_an_https_address(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv(config.MEETING_SERVER_VARIABLE, "http://x.example")
    with pytest.raises(config.ConfigError, match="https"):
        config.meeting_server()
    monkeypatch.setenv(config.MEETING_SERVER_VARIABLE, "")
    assert config.meeting_server() is None and not meeting.signed()


def test_a_short_key_is_refused_and_never_printed(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv(config.JITSI_SECRET_VARIABLES[0], "secret-value")
    monkeypatch.setattr(config, "JITSI_ENV_FILE", "/nonexistent/.env.jitsi")
    with pytest.raises(config.ConfigError) as error:
        config.meeting_jwt_secret()
    assert "secret-value" not in str(error.value)


def test_the_key_is_read_from_the_file_without_an_environment(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    path = tmp_path / ".env.jitsi"
    path.write_text(f'JVB_AUTH_PASSWORD=x\nJWT_APP_SECRET="{"f" * 40}"\n')
    monkeypatch.delenv(config.JITSI_SECRET_VARIABLES[0])
    monkeypatch.setattr(config, "JITSI_ENV_FILE", str(path))
    assert config.meeting_jwt_secret() == "f" * 40


def test_the_token_has_the_claims_the_server_checks(world: World) -> None:
    request = world.approved(0, online=True)
    _, body, _ = parts(meeting.make_token(request, moderator=True))
    start = datetime.fromisoformat(request.starts_at)
    assert body["iss"] == config.MEETING_JWT_ISSUER
    assert body["aud"] == config.MEETING_JWT_AUDIENCE
    assert body["sub"] == config.MEETING_JWT_SUBJECT
    assert body["room"] == meeting.room_of(request.location)
    opens = start - timedelta(minutes=config.MEETING_EARLY_MINUTES)
    assert body["nbf"] == int(opens.timestamp())
    ends = start + timedelta(minutes=request.minutes)
    late = timedelta(minutes=config.MEETING_LATE_MINUTES)
    assert body["exp"] == int((ends + late).timestamp())
    assert body["context"]["user"] == {
        "name": "Interviewer",
        "moderator": True,
    }


def test_the_token_is_signed_with_the_key(world: World) -> None:
    request = world.approved(0, online=True)
    head, body, signature = meeting.make_token(request, False).split(".")
    expected = hmac.new(
        KEY.encode(), f"{head}.{body}".encode(), hashlib.sha256
    )
    assert signature == meeting.b64(expected.digest())
    other = meeting.make_token(request, False, secret="z" * 40)
    assert other.split(".")[2] != signature


def test_the_same_request_gives_the_same_token(world: World) -> None:
    request = world.approved(0, online=True)
    assert meeting.make_token(request, False) == meeting.make_token(
        request, False
    )


def test_the_host_and_the_candidate_differ_by_the_role_only(
    world: World,
) -> None:
    request = world.approved(0, online=True, language="tr")
    _, host, _ = parts(meeting.make_token(request, True))
    _, guest, _ = parts(meeting.make_token(request, False))
    assert host["context"]["user"] == {"name": "Görüşen", "moderator": True}
    assert guest["context"]["user"] == {"name": "Aday", "moderator": False}
    host["context"], guest["context"] = {}, {}
    assert host == guest


def test_a_token_holds_nothing_of_the_candidate(world: World) -> None:
    request = world.approved(0, online=True)
    case = world.cases[0]
    text = json.dumps(parts(meeting.make_token(request, False))[1])
    for value in (case.name, case.email, *case.phones, request.pseudonym):
        assert value not in text


def test_the_email_and_the_calendar_carry_the_candidates_token(
    world: World,
) -> None:
    request = world.approved(0, online=True)
    sink = Sink()
    invitation.send_invitation(world.service, request.id, sink)
    (message,) = sink.messages
    body = message.get_body(("plain",)).get_content()
    token = token_in(body)
    assert parts(token)[1]["context"]["user"]["moderator"] is False
    assert f"{request.location}?jwt={token}#config.subject=" in body
    (event,) = calendar_of(message)[0].walk("VEVENT")
    assert str(event["LOCATION"]).startswith(
        f"{request.location}?jwt={token}#"
    )
    assert str(event["URL"]) == str(event["LOCATION"])


def test_the_preview_shows_a_mark_for_the_link(world: World) -> None:
    request = world.approved(0, online=True)
    shown = invitation.build_preview(request)
    assert "[personal meeting link]" in shown.body
    assert SERVER not in shown.body and "jwt" not in shown.body
    assert meeting.room_of(request.location) not in shown.body


def test_the_turkish_preview_says_it_in_turkish(world: World) -> None:
    request = world.approved(0, online=True, language="tr")
    shown = invitation.build_preview(request)
    assert "[kişiye özel görüşme bağlantısı]" in shown.body
    assert SERVER not in shown.body


def test_a_typed_place_gets_no_token(world: World) -> None:
    sink = Sink()
    sent_invitation(world, sink, location="Room 4")
    assert "jwt" not in str(sink.messages[0])


def test_a_move_gets_a_new_room_and_a_new_token(world: World) -> None:
    sink = Sink()
    number = sent_invitation(world, sink, online=True)
    (first,) = world.service.interviews()
    first_token = token_in(sink.messages[0].get_body(("plain",)).get_content())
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
    approve_and_send(world, moved, sink)
    body = sink.messages[0].get_body(("plain",)).get_content()
    assert moved.location != first.location and meeting.on_server(
        moved.location
    )
    assert first.location not in body and first_token not in body
    assert parts(token_in(body))[1]["room"] == meeting.room_of(moved.location)


def test_a_cancel_has_no_link_and_no_token(world: World) -> None:
    sink = Sink()
    number = sent_invitation(world, sink, online=True)
    sink.messages.clear()
    approve_and_send(world, change(world, number, "cancel"), sink)
    assert "jwt" not in str(sink.messages[0])


def test_the_host_link_opens_the_room_as_a_moderator(world: World) -> None:
    number = sent_invitation(world, Sink(), online=True)
    (found,) = world.service.interviews()
    made = world.service.host_link(number)
    assert made.url.startswith(f"{found.location}?jwt=")
    _, body, _ = parts(token_in(made.url))
    assert body["context"]["user"] == {
        "name": "Interviewer",
        "moderator": True,
    }
    assert body["room"] == meeting.room_of(found.location)
    assert (
        made.opens_at
        < datetime.fromisoformat(found.starts_at)
        < made.closes_at
    )


def test_the_host_link_follows_the_move(world: World) -> None:
    sink = Sink()
    number = sent_invitation(world, sink, online=True)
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
    made = world.service.host_link(number)
    assert made.url.startswith(f"{moved.location}?jwt=")
    assert parts(token_in(made.url))[1]["room"] == meeting.room_of(
        moved.location
    )


def test_the_host_link_is_refused_when_there_is_no_room(world: World) -> None:
    number = sent_invitation(world, Sink(), location="Room 4")
    with pytest.raises(StateError, match="no room on our own"):
        world.service.host_link(number)
    with pytest.raises(NotFoundError):
        world.service.host_link(999)


def test_the_host_link_is_refused_for_a_cancelled_interview(
    world: World,
) -> None:
    sink = Sink()
    number = sent_invitation(world, sink, online=True)
    approve_and_send(world, change(world, number, "cancel"), sink)
    with pytest.raises(StateError, match="cancelled"):
        world.service.host_link(number)


def test_the_host_link_is_refused_when_the_meeting_is_over(
    world: World,
) -> None:
    number = sent_invitation(world, Sink(), online=True)
    (found,) = world.service.interviews()
    late = meeting.window(found)[1] + timedelta(minutes=1)
    with pytest.raises(StateError, match="is over"):
        world.service.host_link(number, now=late)
    world.service.host_link(number, now=late - timedelta(minutes=2))


def test_the_host_link_needs_the_signed_mode(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    number = sent_invitation(world, Sink(), online=True)
    monkeypatch.setenv(config.MEETING_SERVER_VARIABLE, "")
    with pytest.raises(StateError, match="no room on our own"):
        world.service.host_link(number)


def online_interview(env: Env) -> tuple[int, str]:
    case = identity_cases.make_case("classic", identity_cases.SEED)
    pseudonym = env.client.post("/cvs", json={"text": case.text}).json()[
        "pseudonym"
    ]
    made = invite(env, pseudonym, location="").json()
    decide(env, made["id"])
    assert send(env, made["id"]).status_code == 200
    return made["id"], made["location"]


def test_the_api_gives_the_host_link_to_the_approver_only(
    tmp_path: Path,
) -> None:
    env = Env(tmp_path)
    with env.client:
        number, location = online_interview(env)
        path = f"/approvals/interviews/{number}/host-link"
        assert env.client.get(path).status_code in (401, 403)
        reply = env.client.get(path, headers=AUTH)
        assert reply.status_code == 200
        assert reply.headers["cache-control"] == "no-store"
        data = reply.json()
        assert data["url"].startswith(f"{location}?jwt=")
        assert data["opens_at"] < data["closes_at"]
        assert (
            env.client.get(
                path.replace(str(number), "999"), headers=AUTH
            ).status_code
            == 404
        )
    env.close()


def test_the_api_says_which_rooms_are_on_our_server(tmp_path: Path) -> None:
    env = Env(tmp_path)
    with env.client:
        number, _ = online_interview(env)
        listed = env.client.get("/approvals/interviews", headers=AUTH).json()
        assert [i["own_server"] for i in listed] == [True]
        asked = env.client.get(f"/approvals/{number}", headers=AUTH).json()
        assert asked["own_server"] is True
    env.close()


def test_the_api_says_when_a_room_closes(tmp_path: Path) -> None:
    """An interview in a room of ours carries its closing time.

    It is the end of the token window, so the interface can stop offering
    the room once no link opens it.
    """
    env = Env(tmp_path)
    with env.client:
        number, _ = online_interview(env)
        listed = env.client.get("/approvals/interviews", headers=AUTH).json()
        closes = datetime.fromisoformat(listed[0]["room_closes_at"])
        host = env.client.get(
            f"/approvals/interviews/{number}/host-link", headers=AUTH
        ).json()
        assert closes == datetime.fromisoformat(host["closes_at"])
    env.close()


def test_no_list_of_the_api_carries_a_token(tmp_path: Path) -> None:
    env = Env(tmp_path)
    with env.client:
        number, _ = online_interview(env)
        for path in (
            "/approvals",
            "/approvals/interviews",
            f"/approvals/{number}",
        ):
            assert "jwt" not in env.client.get(path, headers=AUTH).text, path
        preview = env.client.get(f"/approvals/{number}/preview", headers=AUTH)
        assert "jwt" not in preview.text
    env.close()


def test_the_api_refuses_a_host_link_for_a_typed_place(tmp_path: Path) -> None:
    env = Env(tmp_path)
    with env.client:
        case = identity_cases.make_case("classic", identity_cases.SEED)
        pseudonym = env.client.post("/cvs", json={"text": case.text}).json()[
            "pseudonym"
        ]
        made = invite(env, pseudonym).json()
        decide(env, made["id"])
        send(env, made["id"])
        path = f"/approvals/interviews/{made['id']}/host-link"
        assert env.client.get(path, headers=AUTH).status_code == 409
    env.close()


def test_the_link_gives_the_room_a_title_in_the_language(
    world: World,
) -> None:
    english = world.approved(0, online=True)
    turkish = world.approved(1, online=True, language="tr")
    assert meeting.link_for(english, False).endswith(
        "#config.subject=%22First%20interview%22"
    )
    assert meeting.link_for(turkish, True).endswith(
        "#config.subject=%22%C4%B0lk%20g%C3%B6r%C3%BC%C5%9Fme%22"
    )


def test_the_title_names_the_kind_of_meeting_not_a_person(
    world: World,
) -> None:
    case = world.cases[0]
    for reason, language in (
        ("technical interview", "en"),
        ("offer discussion", "tr"),
    ):
        request = world.approved(
            0, online=True, reason=reason, language=language
        )
        part = meeting.subject_part(request)
        assert part.startswith("#config.subject=%22")
        for value in (case.name, case.email, request.pseudonym):
            assert value not in part


def test_a_reason_without_a_title_gives_no_title(world: World) -> None:
    request = world.approved(0, online=True)
    unknown = replace(request, reason="a reason nobody listed")
    assert meeting.subject_part(unknown) == ""


def html_of(message) -> str:
    return message.get_body(("html",)).get_content()


def test_the_email_has_a_text_part_and_an_html_part(world: World) -> None:
    sink = Sink()
    sent_invitation(world, sink, online=True)
    (message,) = sink.messages
    assert message.get_body(("plain",)) is not None
    assert message.get_body(("html",)) is not None
    # The calendar file stays an attachment of the same message.
    kinds = [part.get_content_type() for part in message.iter_attachments()]
    assert kinds == ["text/calendar"]


def test_the_html_part_has_the_link_behind_a_phrase(world: World) -> None:
    sink = Sink()
    sent_invitation(world, sink, online=True)
    (message,) = sink.messages
    link = (
        message.get_body(("plain",))
        .get_content()
        .split("Online meeting: ")[1]
        .split()[0]
    )
    page = html_of(message)
    assert f'href="{link}"' in page.replace("&amp;", "&")
    assert ">Join the interview</a>" in page
    # The address is written once, as the target, not as visible text.
    assert page.count(SERVER) == 1


def test_the_plain_part_keeps_the_written_link(world: World) -> None:
    sink = Sink()
    sent_invitation(world, sink, online=True)
    text = sink.messages[0].get_body(("plain",)).get_content()
    assert f"{SERVER}/" in text and "?jwt=" in text


def test_the_html_part_fetches_nothing_from_outside(world: World) -> None:
    sink = Sink()
    sent_invitation(world, sink, online=True)
    page = html_of(sink.messages[0]).lower()
    for tag in ("<img", "<link", "<script", "<iframe", "src=", "url("):
        assert tag not in page


def test_the_html_part_escapes_the_text() -> None:
    page = invitation.html_body("<b>x</b> & https://h/r", "https://h/r", "en")
    assert "<b>" not in page and "&lt;b&gt;" in page and "&amp;" in page


def test_a_turkish_invitation_says_the_phrase_in_turkish(
    world: World,
) -> None:
    sink = Sink()
    sent_invitation(world, sink, online=True, language="tr")
    assert ">Görüşmeye katılın</a>" in html_of(sink.messages[0])


def test_a_move_has_an_html_part_with_the_new_link(world: World) -> None:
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
    approve_and_send(world, moved, sink)
    page = html_of(sink.messages[0])
    assert meeting.room_of(moved.location) in page
    assert meeting.room_of(first.location) not in page


def test_a_cancel_has_no_html_part(world: World) -> None:
    sink = Sink()
    number = sent_invitation(world, sink, online=True)
    sink.messages.clear()
    approve_and_send(world, change(world, number, "cancel"), sink)
    assert sink.messages[0].get_body(("html",)) is None


def test_a_typed_place_has_no_html_part(world: World) -> None:
    sink = Sink()
    sent_invitation(world, sink, location="Room 4")
    assert sink.messages[0].get_body(("html",)) is None
