import secrets
import socket
import time
from datetime import UTC, datetime, timedelta, timezone
from email.message import EmailMessage
from pathlib import Path

import httpx
import pytest
from icalendar import Calendar

import config
from eval import identity_cases
from src.approval import invitation
from src.approval.invitation import InvitationError
from src.approval.service import ApprovalError, ApprovalService
from src.identity import detect
from src.identity.store import IdentityStore

KEY = "invitation-passphrase-" + "y" * 24
# Ten years ahead of the day they were written, on the same weekdays: the
# service reads the real clock when it sends, and a start that has passed is
# refused (the tests failed on 2026-11-30 when the first one passed).
NOW = datetime(2036, 11, 21, 8, 0, tzinfo=UTC)
START = datetime(2036, 12, 2, 12, 30, tzinfo=timezone(timedelta(hours=3)))
SENDER = "recruiting@citehire.local"


class Sink:
    """A mail server that keeps the messages, or fails."""

    def __init__(self, fail: Exception | None = None) -> None:
        self.messages: list[EmailMessage] = []
        self.fail = fail

    def __call__(self, message: EmailMessage) -> None:
        if self.fail:
            raise self.fail
        self.messages.append(message)


class World:
    """An open store with two candidates and a service over it."""

    def __init__(self, path: Path) -> None:
        self.store = IdentityStore(path, KEY)
        self.service = ApprovalService(self.store)
        self.cases = [
            identity_cases.make_case("classic", identity_cases.SEED + n)
            for n in range(2)
        ]
        self.pseudonyms = [
            self.store.add(detect.separate(c.text).identity)
            for c in self.cases
        ]

    def slot(self) -> datetime:
        """Give START, then a time a week later each time: one recruiter,
        so two interviews cannot share a time."""
        self.booked = getattr(self, "booked", -1) + 1
        return START + timedelta(days=7 * self.booked)

    def approved(self, index: int = 0, **kwargs):
        kwargs.setdefault("minutes", 60)
        request = self.service.request(
            self.pseudonyms[index],
            "invitation",
            "agent",
            kwargs.pop("reason", "first interview"),
            self.slot(),
            now=NOW,
            **kwargs,
        )
        return self.service.decide(request.id, "reviewer", True)


@pytest.fixture
def world(tmp_path: Path):
    built = World(tmp_path / "id.db")
    yield built
    built.store.close()


def sent_message(world: World, index: int = 0, **kwargs) -> EmailMessage:
    request = world.approved(index, **kwargs)
    sink = Sink()
    invitation.send_invitation(world.service, request.id, sink)
    (message,) = sink.messages
    return message


def calendar_of(
    message: EmailMessage, method: str = "REQUEST"
) -> tuple[Calendar, str]:
    part = next(message.iter_attachments())
    assert part.get_content_type() == "text/calendar"
    assert part.get_param("method") == method
    assert part.get_filename() == invitation.FILENAME
    text = part.get_content()
    return Calendar.from_ical(text), text


def test_the_email_goes_to_the_approved_candidate_only(world: World) -> None:
    message = sent_message(world, 0)
    case, other = world.cases
    assert case.email in message["To"] and other.email not in str(message)
    assert message["From"] == SENDER
    text = str(message)
    for value in (other.name, other.email, *other.phones):
        assert value not in text


def test_the_body_says_when_how_long_where_and_nothing_else(
    world: World,
) -> None:
    message = sent_message(world, 0, location="Room 4")
    body = message.get_body(("plain",)).get_content()
    first = world.cases[0].name.split()[0]
    assert f"Hello {first}," in body
    assert "first interview" in body
    assert "Tuesday, 2 December 2036, 09:30 (UTC+00:00)" in body
    assert "60 minutes" in body and "Where: Room 4" in body
    for pseudonym in world.pseudonyms:
        assert pseudonym not in str(message)
    for word in ("score", "rank", "CV", "Python"):
        assert word not in body


def test_the_turkish_email_and_subject_are_used_when_asked(
    world: World,
) -> None:
    message = sent_message(
        world, 0, language="tr", reason="technical interview"
    )
    assert message["Subject"] == "teknik görüşme daveti"
    body = message.get_body(("plain",)).get_content()
    assert body.startswith("Merhaba") and "60 dakika" in body


def test_each_reason_has_a_subject_in_both_languages() -> None:
    for language in invitation.TOPICS:
        for reason in ("first interview", "second interview"):
            assert invitation.TOPICS[language][reason]
    from src.approval.service import LANGUAGES, REASONS

    assert set(invitation.TOPICS) == set(LANGUAGES)
    for topics in invitation.TOPICS.values():
        assert set(topics) == set(REASONS)


def test_the_calendar_file_is_a_valid_approved_event(
    world: World,
) -> None:
    message = sent_message(world, 0, location="Room 4")
    calendar, _ = calendar_of(message)
    assert str(calendar["VERSION"]) == "2.0"
    assert str(calendar["METHOD"]) == "REQUEST"
    (event,) = calendar.walk("VEVENT")
    start = event["DTSTART"].dt
    assert start == START.astimezone(UTC)
    assert event["DTEND"].dt - start == timedelta(minutes=60)
    assert str(event["SUMMARY"]) == "First interview"
    assert str(event["LOCATION"]) == "Room 4"
    assert str(event["ORGANIZER"]) == f"mailto:{SENDER}"
    assert str(event["ATTENDEE"]) == f"mailto:{world.cases[0].email}"
    assert str(event["UID"]).startswith("approval-")
    assert str(event["UID"]).endswith("@citehire.local")


def test_the_calendar_text_follows_the_line_rules(world: World) -> None:
    _, text = calendar_of(
        sent_message(world, 0, location="Şişli ofis, 3. kat; oda 4 " * 4)
    )
    assert text.endswith("\r\n") and "\n" not in text.replace("\r\n", "")
    lines = text.split("\r\n")[:-1]
    assert lines[0] == "BEGIN:VCALENDAR" and lines[-1] == "END:VCALENDAR"
    assert all(len(line.encode("utf-8")) <= 75 for line in lines)
    assert sum(line.startswith("BEGIN:") for line in lines) == sum(
        line.startswith("END:") for line in lines
    )


def test_special_characters_survive_the_calendar_round_trip(
    world: World,
) -> None:
    place = "Şişli ofis, 3. kat; oda 4\\a " * 3
    message = sent_message(world, 0, location=place.strip())
    calendar, _ = calendar_of(message)
    (event,) = calendar.walk("VEVENT")
    assert str(event["LOCATION"]) == place.strip()


def test_folding_never_cuts_a_character_and_round_trips() -> None:
    line = "LOCATION:" + "ğüşiöç" * 30
    folded = invitation.fold(line)
    parts = folded.split("\r\n ")
    assert all(len(p.encode("utf-8")) <= 75 for p in parts)
    assert "".join(parts) == line


def test_no_address_means_no_email_and_the_request_returns(
    world: World,
) -> None:
    store = world.store
    bare = store.add(detect.IdentityRecord(name="Nobody Here"))
    request = world.service.request(
        bare, "invitation", "agent", "first interview", START, now=NOW
    )
    world.service.decide(request.id, "reviewer", True)
    sink = Sink()
    with pytest.raises(InvitationError, match="no usable e-mail"):
        invitation.send_invitation(world.service, request.id, sink)
    assert sink.messages == []
    assert world.service.get(request.id).claimed_at is None


def sent_to_record(world: World, *emails: str):
    """Approve an invitation for a candidate with exactly these addresses."""
    record = detect.IdentityRecord(name="Test Person", emails=emails)
    request = world.service.request(
        world.store.add(record),
        "invitation",
        "agent",
        "first interview",
        START,
        now=NOW,
    )
    world.service.decide(request.id, "reviewer", True)
    sink = Sink()
    return request, sink


@pytest.mark.parametrize(
    "address", ["rené.ruppersberger@example.com", "sihsanoğlu95@example.com"]
)
def test_an_accented_address_is_not_used_and_nothing_is_sent(
    world: World, address: str
) -> None:
    request, sink = sent_to_record(world, address)
    with pytest.raises(InvitationError, match="no usable e-mail"):
        invitation.send_invitation(world.service, request.id, sink)
    assert sink.messages == []
    assert world.service.get(request.id).claimed_at is None


def test_the_plain_address_is_chosen_when_there_are_two(world: World) -> None:
    request, sink = sent_to_record(
        world, "rené@example.com", "rene@example.com"
    )
    invitation.send_invitation(world.service, request.id, sink)
    assert [m["To"].addresses[0].addr_spec for m in sink.messages] == [
        "rene@example.com"
    ]


def test_an_accented_address_is_still_taken_out_of_a_cv() -> None:
    # The scan keeps its wide pattern: the whole address leaves the content,
    # so nothing of it is left behind even though it is never used.
    text = "Test Person\nrené.ruppersberger@example.com\nPython developer\n"
    separated = detect.separate(text)
    assert separated.identity.emails == ("rené.ruppersberger@example.com",)
    assert "ruppersberger" not in separated.content
    assert "@" not in separated.content


def test_nothing_is_sent_without_an_approval(world: World) -> None:
    sink = Sink()
    pending = world.service.request(
        world.pseudonyms[0],
        "invitation",
        "agent",
        "first interview",
        world.slot(),
        now=NOW,
    )
    with pytest.raises(ApprovalError, match="is pending"):
        invitation.send_invitation(world.service, pending.id, sink)
    rejected = world.service.request(
        world.pseudonyms[0],
        "invitation",
        "agent",
        "first interview",
        world.slot(),
        now=NOW,
    )
    world.service.decide(rejected.id, "reviewer", False)
    with pytest.raises(ApprovalError, match="is rejected"):
        invitation.send_invitation(world.service, rejected.id, sink)
    assert sink.messages == [] and world.store.audit_log() == []


def test_an_approved_invitation_is_sent_once(world: World) -> None:
    request = world.approved(0)
    sink = Sink()
    done = invitation.send_invitation(world.service, request.id, sink)
    assert done.completed_at is not None and len(sink.messages) == 1
    with pytest.raises(ApprovalError, match="already used"):
        invitation.send_invitation(world.service, request.id, sink)
    assert len(sink.messages) == 1
    assert len(world.store.audit_log()) == 1


def test_a_failed_send_can_be_tried_again_on_the_same_approval(
    world: World,
) -> None:
    request = world.approved(0)
    with pytest.raises(InvitationError, match="could not be sent"):
        invitation.send_invitation(
            world.service,
            request.id,
            Sink(InvitationError("the e-mail could not be sent: down")),
        )
    sink = Sink()
    invitation.send_invitation(world.service, request.id, sink)
    assert len(sink.messages) == 1
    assert len(world.store.audit_log()) == 2


def test_an_unreachable_mail_server_is_reported_without_details(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("SMTP_HOST", "127.0.0.1")
    monkeypatch.setenv("SMTP_PORT", "1")
    request = world.approved(0)
    with pytest.raises(InvitationError, match="could not be sent"):
        invitation.send_invitation(world.service, request.id)
    assert world.service.get(request.id).claimed_at is None


def test_the_smtp_settings_default_to_maildev_and_can_be_changed(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    for name in ("SMTP_HOST", "SMTP_PORT"):
        monkeypatch.delenv(name, raising=False)
    assert config.smtp_server() == ("127.0.0.1", 1025)
    monkeypatch.setenv("SMTP_HOST", "mail.local")
    monkeypatch.setenv("SMTP_PORT", "2525")
    assert config.smtp_server() == ("mail.local", 2525)
    for bad in ("abc", "0", "70000"):
        monkeypatch.setenv("SMTP_PORT", bad)
        with pytest.raises(config.ConfigError):
            config.smtp_server()


def maildev_up() -> bool:
    try:
        with socket.create_connection(("127.0.0.1", 1025), timeout=1):
            pass
        return httpx.get("http://127.0.0.1:1080/healthz", timeout=2).is_success
    except (OSError, httpx.HTTPError):
        return False


def mails_to(address: str, wait: float = 5.0) -> list[dict]:
    """Return the mails MailDev holds for an address, waiting for the first.

    MailDev stores a mail a moment after the SMTP call returns, so the
    inbox is read until the mail shows or the time is up.
    """
    deadline = time.monotonic() + wait
    while True:
        mails = httpx.get("http://127.0.0.1:1080/email", timeout=5).json()
        mine = [
            m for m in mails if any(t["address"] == address for t in m["to"])
        ]
        if mine or time.monotonic() >= deadline:
            return mine
        time.sleep(0.1)


@pytest.mark.skipif(not maildev_up(), reason="MailDev is not running")
def test_the_invitation_and_the_calendar_file_reach_maildev(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    for name in ("SMTP_HOST", "SMTP_PORT"):
        monkeypatch.delenv(name, raising=False)
    # A candidate of its own, with an address no other run has: MailDev's
    # inbox is shared by every test run on the machine (two runs
    # at once, with the same address in both, failed 14 times in 20 because
    # each found the other's mail and deleted it).
    # Only a plain ASCII address: about one case in eight has an accent in
    # it, and MailDev does not list such an address under the same text.
    case = identity_cases.make_case("classic", secrets.randbelow(2**31))
    while not case.email.isascii():
        case = identity_cases.make_case("classic", secrets.randbelow(2**31))
    world.cases.append(case)
    world.pseudonyms.append(
        world.store.add(detect.separate(case.text).identity)
    )
    request = world.approved(len(world.cases) - 1, location="Room 4")
    invitation.send_invitation(world.service, request.id)
    mine = mails_to(case.email)
    try:
        assert len(mine) == 1
        mail = mine[0]
        assert mail["subject"] == "Invitation to a first interview"
        assert mail["from"][0]["address"] == SENDER
        (attachment,) = mail["attachments"]
        assert attachment["fileName"] == invitation.FILENAME
        raw = httpx.get(
            f"http://127.0.0.1:1080/email/{mail['id']}/attachment/"
            f"{attachment['generatedFileName']}",
            timeout=5,
        ).text
        (event,) = Calendar.from_ical(raw).walk("VEVENT")
        assert str(event["LOCATION"]) == "Room 4"
        assert event["DTSTART"].dt == START.astimezone(UTC)
    finally:
        for m in mine:
            httpx.delete(f"http://127.0.0.1:1080/email/{m['id']}", timeout=5)
