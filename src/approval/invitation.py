"""The invitation: an e-mail and a calendar file made from an approved request.

The same two things are written for a change to a sent invitation: a
reschedule sends the new time as an update of the calendar entry (same UID,
a higher SEQUENCE, so a calendar program moves the entry instead of adding
one) and a cancel sends METHOD:CANCEL for it. Each is a request of its own
and waits for its own approval.

Everything in the message comes from the approved request (the reason, the
time, the length, the place, the language) and from the identity the
approval service opens for it (the name and the address of the one
candidate invited). Nothing about the ranking, the score or the CV is in
it, and nothing is sent unless `send_invitation` is called with the id of
an approved request: the sending runs inside `ApprovalService.carry_out`,
the only place the identity is opened.

The place is the typed text or, for an online meeting, an address made for
this one request (meeting.py): a move carries a new address and says the
earlier one no longer counts, a cancel carries none.

Development sends to MailDev, which delivers nothing (config.smtp_server).
The calendar file is plain RFC 5545 text written here (a short, fixed
shape), and the tests parse it with a real calendar library.

What it does not do: retry on its own, track replies, or pick a time.
"""

import html
import re
import smtplib
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from email.message import EmailMessage

import config
from src.approval import meeting
from src.approval.log import Request
from src.approval.schedule import Schedule
from src.approval.service import ACTIONS, ApprovalError, ApprovalService
from src.identity.detect import EMAIL_PATTERN, IdentityRecord

# The only addresses an invitation is sent to: plain ASCII (decided
# 2026-11-12). A letter with an accent before the @
# needs the SMTPUTF8 extension on both ends; how many providers take it is
# not measured, and the mail catcher shows such an address garbled. The
# identity scan keeps its wider pattern on purpose: an accented address must
# still be taken out of a CV, or part of it would stay in the content.
ADDRESS_PATTERN = re.compile(EMAIL_PATTERN.pattern, re.ASCII)

# The subject and the name of the meeting, by language and reason.
TOPICS = {
    "en": {
        "first interview": "first interview",
        "second interview": "second interview",
        "technical interview": "technical interview",
        "offer discussion": "offer discussion",
    },
    "tr": {
        "first interview": "ilk görüşme",
        "second interview": "ikinci görüşme",
        "technical interview": "teknik görüşme",
        "offer discussion": "teklif görüşmesi",
    },
}
# The subject, by action and language.
SUBJECT = {
    "invitation": {
        "en": "Invitation to a {topic}",
        "tr": "{topic} daveti",
    },
    "reschedule": {
        "en": "New time for your {topic}",
        "tr": "{topic} için yeni zaman",
    },
    "cancel": {
        "en": "Your {topic} is cancelled",
        "tr": "{topic} iptal edildi",
    },
}
BODY = {
    "invitation": {
        "en": (
            "Hello{name},\n\n"
            "We would like to invite you to a {topic}.\n\n"
            "When: {when}\n"
            "Duration: {minutes} minutes\n"
            "{where}\n"
            "A calendar file is attached. Please reply to this e-mail to "
            "confirm.\n"
        ),
        "tr": (
            "Merhaba{name},\n\n"
            "Sizi bir {topic} için davet etmek istiyoruz.\n\n"
            "Zaman: {when}\n"
            "Süre: {minutes} dakika\n"
            "{where}\n"
            "Takvim dosyası ekte. Onaylamak için bu e-postayı yanıtlayın.\n"
        ),
    },
    "reschedule": {
        "en": (
            "Hello{name},\n\n"
            "The time of your {topic} has changed.\n\n"
            "New time: {when}\n"
            "Duration: {minutes} minutes\n"
            "{where}\n"
            "The attached calendar file replaces the earlier one. Please "
            "reply to this e-mail to confirm.\n"
        ),
        "tr": (
            "Merhaba{name},\n\n"
            "{topic} zamanı değişti.\n\n"
            "Yeni zaman: {when}\n"
            "Süre: {minutes} dakika\n"
            "{where}\n"
            "Ekteki takvim dosyası öncekinin yerine geçer. Onaylamak için "
            "bu e-postayı yanıtlayın.\n"
        ),
    },
    "cancel": {
        "en": (
            "Hello{name},\n\n"
            "We have to cancel your {topic} planned for {when}. We are "
            "sorry for the inconvenience.\n"
        ),
        "tr": (
            "Merhaba{name},\n\n"
            "{when} için planlanan {topic} iptal edildi. Verdiğimiz "
            "rahatsızlıktan dolayı özür dileriz.\n"
        ),
    },
}
WHERE = {"en": "Where: {place}\n", "tr": "Yer: {place}\n"}
# An online meeting address: a link, not a place. The line says it is for
# this meeting only, and a move says the earlier address no longer counts
# (every invitation and every move has an address of its own).
ONLINE = {
    "invitation": {
        "en": (
            "Online meeting: {place}\n"
            "This address is for your meeting only; please do not share "
            "it.\n"
        ),
        "tr": (
            "Çevrimiçi görüşme: {place}\n"
            "Bu adres yalnızca sizin görüşmeniz içindir; lütfen "
            "paylaşmayın.\n"
        ),
    },
    "reschedule": {
        "en": (
            "Online meeting: {place}\n"
            "This is a new address: the earlier one does not work for this "
            "meeting. Please do not share it.\n"
        ),
        "tr": (
            "Çevrimiçi görüşme: {place}\n"
            "Bu yeni bir adres: öncekisi bu görüşme için geçerli değil. "
            "Lütfen paylaşmayın.\n"
        ),
    },
}
FILENAME = "invitation.ics"
FOLD_AT = 75


class InvitationError(Exception):
    """The invitation cannot be made or sent."""


class NoAddressError(InvitationError):
    """The candidate has no usable e-mail address."""


def escape(text: str) -> str:
    """Escape a text value of a calendar property (RFC 5545, 3.3.11)."""
    return (
        text.replace("\\", "\\\\")
        .replace(";", r"\;")
        .replace(",", "\\,")
        .replace("\r\n", "\\n")
        .replace("\n", "\\n")
    )


def fold(line: str) -> str:
    """Fold a calendar line at 75 octets without cutting a character."""
    out, current, size = [], "", 0
    for char in line:
        width = len(char.encode("utf-8"))
        limit = FOLD_AT if not out else FOLD_AT - 1
        if size + width > limit:
            out.append(current)
            current, size = char, width
        else:
            current += char
            size += width
    out.append(current)
    return "\r\n ".join(out)


def stamp(moment: datetime) -> str:
    """Write a moment as a UTC calendar date-time."""
    return moment.astimezone(UTC).strftime("%Y%m%dT%H%M%SZ")


def topic_of(request: Request) -> str:
    """Return the name of the meeting in the request's language."""
    return TOPICS[request.language][request.reason]


def title_of(request: Request) -> str:
    """Return the title of the calendar event: the name of the meeting.

    The same for an invitation, a move and a cancel of one meeting (they
    share one event): the calendar program shows a move or a cancel by the
    event's method and status, not by its title. Capitalised with the
    Turkish "i" kept dotted ("İlk görüşme"). It holds no name.
    """
    topic = topic_of(request)
    first = topic[0]
    if request.language == "tr" and first == "i":
        first = "İ"
    else:
        first = first.upper()
    return first + topic[1:]


def subject_of(request: Request) -> str:
    """Return the subject of the e-mail of a request, in its language."""
    return SUBJECT[request.action][request.language].format(
        topic=topic_of(request)
    )


def person(record: IdentityRecord) -> str:
    """Return the candidate's display name for a header, or a fallback."""
    name = (record.name or "").replace('"', "").strip()
    return " ".join(name.split()) or "Candidate"


def build_calendar(
    request: Request,
    record: IdentityRecord,
    address: str,
    sender: str = config.INVITATION_SENDER,
    now: datetime | None = None,
    sequence: int = 0,
) -> str:
    """Write the calendar file of an approved request.

    Args:
        request: The approved request: when, how long, where, why.
        record: The opened identity of the candidate.
        address: The candidate's e-mail address.
        sender: The organizer's address.
        now: The current time for DTSTAMP; replaced in tests.
        sequence: The revision of the calendar entry; it grows with every
            change, or a calendar program ignores the update.
    """
    cancelled = request.action == "cancel"
    start = datetime.fromisoformat(request.starts_at)
    end = start + timedelta(minutes=request.minutes)
    lines = [
        "BEGIN:VCALENDAR",
        "VERSION:2.0",
        "PRODID:-//CiteHire//Invitation//EN",
        "CALSCALE:GREGORIAN",
        f"METHOD:{'CANCEL' if cancelled else 'REQUEST'}",
        "BEGIN:VEVENT",
        f"UID:approval-{request.parent_id or request.id}@citehire.local",
        f"SEQUENCE:{sequence}",
        f"DTSTAMP:{stamp(now or datetime.now(UTC))}",
        f"DTSTART:{stamp(start)}",
        f"DTEND:{stamp(end)}",
        f"SUMMARY:{escape(title_of(request))}",
        f"ORGANIZER:mailto:{sender}",
        f'ATTENDEE;CN="{person(record)}";RSVP=TRUE:mailto:{address}',
        f"STATUS:{'CANCELLED' if cancelled else 'CONFIRMED'}",
    ]
    # A cancelled meeting carries no place or address. A link goes into URL
    # as well as LOCATION: calendar programs read the join link from there.
    if request.location and not cancelled:
        # On our own server the candidate's link carries a token, or is a
        # short link that adds it when it is opened.
        place = meeting.candidate_link(request, request.id)
        lines.append(f"LOCATION:{escape(place)}")
        if meeting.is_link(place):
            lines.append(f"URL:{place}")
    lines += ["END:VEVENT", "END:VCALENDAR"]
    return "".join(fold(line) + "\r\n" for line in lines)


@dataclass(frozen=True)
class Preview:
    """What an invitation says, with the candidate's name left as a mark."""

    subject: str
    body: str
    attachment: str


# Stands for the name in a preview: the identity is opened only when the
# invitation is sent, so what a person approves is shown without it.
NAME_MARK = {"en": " [candidate name]", "tr": " [aday adı]"}


# What the preview shows where the candidate's link will be: the address of
# a room on our own server is not shown to the person who approves (a mark,
# like the candidate's name); the e-mail carries the link itself.
LINK_MARK = {
    "en": "[personal meeting link]",
    "tr": "[kişiye özel görüşme bağlantısı]",
}


def where_text(request: Request, joined: bool = False) -> str:
    """Write the place or the online address lines of a request, or "".

    A cancel has none: the meeting is not taking place. `joined` puts the
    candidate's token on an address of our own server: the e-mail carries
    it, the preview for the person who approves shows a mark instead of the
    address (the address is the way into the room and is not needed there).
    """
    if not request.location or request.action == "cancel":
        return ""
    if meeting.is_link(request.location):
        if joined:
            place = meeting.candidate_link(request, request.id)
        elif meeting.on_server(request.location):
            place = LINK_MARK[request.language]
        else:
            place = request.location.strip()
        return ONLINE[request.action][request.language].format(place=place)
    return WHERE[request.language].format(place=request.location)


def render_body(
    request: Request,
    name: str,
    schedule: Schedule | None = None,
    joined: bool = False,
) -> str:
    """Write the text of the invitation; `name` is " Ayşe" or a mark.

    The time is written on the wall clock of the schedule's zone with its
    offset from UTC, so a reader needs no conversion; the calendar file
    carries the same moment in UTC and a calendar program shows it in the
    reader's own zone.
    """
    start = datetime.fromisoformat(request.starts_at)
    return BODY[request.action][request.language].format(
        name=name,
        topic=topic_of(request),
        when=(schedule or Schedule.from_config()).when_text(
            start, request.language
        ),
        minutes=request.minutes,
        where=where_text(request, joined),
    )


def build_preview(request: Request) -> Preview:
    """Show an approved or waiting invitation without opening an identity."""
    return Preview(
        subject_of(request),
        render_body(request, NAME_MARK[request.language]),
        FILENAME,
    )


# The words a link to our own meeting room is written behind in the HTML
# part of the e-mail: the plain text part keeps the address written out.
JOIN = {"en": "Join the interview", "tr": "Görüşmeye katılın"}


def html_body(text: str, link: str, language: str) -> str:
    """Make the HTML part of an e-mail: the text, the link behind a phrase.

    Everything is escaped, and nothing is fetched from outside (no image,
    no style sheet): it is the text of the plain part with one link.
    """
    label = html.escape(JOIN[language])
    before, _, after = text.partition(link)
    anchor = f'<a href="{html.escape(link, quote=True)}">{label}</a>'
    return (
        '<html><body><div style="white-space: pre-wrap">'
        f"{html.escape(before)}{anchor}{html.escape(after)}"
        "</div></body></html>"
    )


def build_message(
    request: Request,
    record: IdentityRecord,
    sender: str = config.INVITATION_SENDER,
    now: datetime | None = None,
    sequence: int = 0,
) -> EmailMessage:
    """Make the e-mail of an approved request with its calendar file.

    Args:
        request: The approved invitation, reschedule or cancel.
        record: The opened identity of the candidate.
        sender: The organizer's address.
        now: The current time for DTSTAMP; replaced in tests.
        sequence: The revision of the calendar entry (see build_calendar).

    Raises:
        InvitationError: If the candidate has no usable e-mail address.
            An address with a non-ASCII letter is not usable, however
            well formed; the first plain ASCII address is used.
    """
    address = next(
        (e for e in record.emails if ADDRESS_PATTERN.fullmatch(e)), None
    )
    if address is None:
        raise NoAddressError("the candidate has no usable e-mail address")
    first = (record.name or "").split()
    message = EmailMessage()
    message["From"] = sender
    message["To"] = f'"{person(record)}" <{address}>'
    message["Subject"] = subject_of(request)
    text = render_body(request, f" {first[0]}" if first else "", joined=True)
    message.set_content(text)
    if request.action != "cancel" and meeting.on_server(request.location):
        link = meeting.candidate_link(request, request.id)
        message.add_alternative(
            html_body(text, link, request.language), subtype="html"
        )
    message.add_attachment(
        build_calendar(request, record, address, sender, now, sequence).encode(
            "utf-8"
        ),
        maintype="text",
        subtype="calendar",
        filename=FILENAME,
        params={
            "method": "CANCEL" if request.action == "cancel" else "REQUEST",
            "charset": "utf-8",
        },
    )
    return message


def smtp_send(message: EmailMessage) -> None:
    """Hand a message to the configured SMTP server."""
    host, port = config.smtp_server()
    try:
        with smtplib.SMTP(host, port, timeout=10) as server:
            server.send_message(message)
    except (OSError, smtplib.SMTPException) as error:
        raise InvitationError(
            f"the e-mail could not be sent: {type(error).__name__}"
        ) from error


class Delivery:
    """The action `carry_out` runs: build the message and send it."""

    def __init__(
        self,
        deliver: Callable[[EmailMessage], None] = smtp_send,
        sender: str = config.INVITATION_SENDER,
        sequence: int = 0,
    ) -> None:
        """Keep how to send, who the mail is from and the revision number."""
        self.deliver = deliver
        self.sender = sender
        self.sequence = sequence

    def __call__(self, request: Request, record: IdentityRecord) -> None:
        """Send the e-mail of one approved request."""
        if request.action not in ACTIONS:
            raise ApprovalError(f"cannot send a {request.action}")
        self.deliver(
            build_message(request, record, self.sender, sequence=self.sequence)
        )


def send_invitation(
    service: ApprovalService,
    request_id: int,
    deliver: Callable[[EmailMessage], None] = smtp_send,
    now: datetime | None = None,
) -> Request:
    """Send the e-mail of an approved request (invitation or change), once.

    The identity is opened inside the approval service for this one send
    (and audited). If sending fails the request is given back, so the same
    approval can be tried again; once sent it cannot be used again.

    Raises:
        ApprovalError: If the request is not approved or already used.
        InvitationError: If the candidate has no address or the mail
            server did not take the message.
    """
    # The revision is read before the request is taken: it is the number of
    # requests of this interview carried out so far, and only one change of
    # an interview can be open at a time, so it cannot move meanwhile.
    sequence = service.sequence(service.get(request_id))
    return service.carry_out(
        request_id, Delivery(deliver, sequence=sequence), now
    )
