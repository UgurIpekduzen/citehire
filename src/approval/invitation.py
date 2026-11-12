"""The invitation: an e-mail and a calendar file made from an approved request.

Everything in the message comes from the approved request (the reason, the
time, the length, the place, the language) and from the identity the
approval service opens for it (the name and the address of the one
candidate invited). Nothing about the ranking, the score or the CV is in
it, and nothing is sent unless `send_invitation` is called with the id of
an approved request: the sending runs inside `ApprovalService.carry_out`,
the only place the identity is opened.

Development sends to MailDev, which delivers nothing (config.smtp_server).
The calendar file is plain RFC 5545 text written here (a short, fixed
shape), and the tests parse it with a real calendar library.

What it does not do: retry on its own, track replies, or pick a time.
"""

import re
import smtplib
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from email.message import EmailMessage

import config
from src.approval.log import Request
from src.approval.service import ApprovalError, ApprovalService
from src.identity.detect import EMAIL_PATTERN, IdentityRecord

# The only addresses an invitation is sent to: plain ASCII (the owner's
# decision of 2026-11-12, CITE-215). A letter with an accent before the @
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
SUBJECT = {
    "en": "Invitation to a {topic}",
    "tr": "{topic} daveti",
}
BODY = {
    "en": (
        "Hello{name},\n\n"
        "We would like to invite you to a {topic}.\n\n"
        "When: {when} UTC\n"
        "Duration: {minutes} minutes\n"
        "{where}\n"
        "A calendar file is attached. Please reply to this e-mail to "
        "confirm.\n"
    ),
    "tr": (
        "Merhaba{name},\n\n"
        "Sizi bir {topic} için davet etmek istiyoruz.\n\n"
        "Zaman: {when} UTC\n"
        "Süre: {minutes} dakika\n"
        "{where}\n"
        "Takvim dosyası ekte. Onaylamak için bu e-postayı yanıtlayın.\n"
    ),
}
WHERE = {"en": "Where: {place}\n", "tr": "Yer: {place}\n"}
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
) -> str:
    """Write the calendar file of an approved invitation.

    Args:
        request: The approved request: when, how long, where, why.
        record: The opened identity of the candidate.
        address: The candidate's e-mail address.
        sender: The organizer's address.
        now: The current time for DTSTAMP; replaced in tests.
    """
    start = datetime.fromisoformat(request.starts_at)
    end = start + timedelta(minutes=request.minutes)
    lines = [
        "BEGIN:VCALENDAR",
        "VERSION:2.0",
        "PRODID:-//CiteHire//Invitation//EN",
        "CALSCALE:GREGORIAN",
        "METHOD:REQUEST",
        "BEGIN:VEVENT",
        f"UID:approval-{request.id}@citehire.local",
        f"DTSTAMP:{stamp(now or datetime.now(UTC))}",
        f"DTSTART:{stamp(start)}",
        f"DTEND:{stamp(end)}",
        f"SUMMARY:{escape(SUBJECT[request.language].format(topic=topic_of(request)))}",
        f"ORGANIZER:mailto:{sender}",
        f'ATTENDEE;CN="{person(record)}";RSVP=TRUE:mailto:{address}',
        "STATUS:CONFIRMED",
    ]
    if request.location:
        lines.append(f"LOCATION:{escape(request.location)}")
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


def render_body(request: Request, name: str) -> str:
    """Write the text of the invitation; `name` is " Ayşe" or a mark."""
    start = datetime.fromisoformat(request.starts_at)
    return BODY[request.language].format(
        name=name,
        topic=topic_of(request),
        when=start.astimezone(UTC).strftime("%Y-%m-%d %H:%M"),
        minutes=request.minutes,
        where=(
            WHERE[request.language].format(place=request.location)
            if request.location
            else ""
        ),
    )


def build_preview(request: Request) -> Preview:
    """Show an approved or waiting invitation without opening an identity."""
    return Preview(
        SUBJECT[request.language].format(topic=topic_of(request)),
        render_body(request, NAME_MARK[request.language]),
        FILENAME,
    )


def build_message(
    request: Request,
    record: IdentityRecord,
    sender: str = config.INVITATION_SENDER,
    now: datetime | None = None,
) -> EmailMessage:
    """Make the invitation e-mail with its calendar file attached.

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
    message["Subject"] = SUBJECT[request.language].format(
        topic=topic_of(request)
    )
    message.set_content(render_body(request, f" {first[0]}" if first else ""))
    message.add_attachment(
        build_calendar(request, record, address, sender, now).encode("utf-8"),
        maintype="text",
        subtype="calendar",
        filename=FILENAME,
        params={"method": "REQUEST", "charset": "utf-8"},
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
    ) -> None:
        """Keep how to send and who the mail is from."""
        self.deliver = deliver
        self.sender = sender

    def __call__(self, request: Request, record: IdentityRecord) -> None:
        """Send the invitation of one approved request."""
        if request.action != "invitation":
            raise ApprovalError(f"cannot send a {request.action}")
        self.deliver(build_message(request, record, self.sender))


def send_invitation(
    service: ApprovalService,
    request_id: int,
    deliver: Callable[[EmailMessage], None] = smtp_send,
) -> Request:
    """Send the invitation of an approved request, once.

    The identity is opened inside the approval service for this one send
    (and audited). If sending fails the request is given back, so the same
    approval can be tried again; once sent it cannot be used again.

    Raises:
        ApprovalError: If the request is not approved or already used.
        InvitationError: If the candidate has no address or the mail
            server did not take the message.
    """
    return service.carry_out(request_id, Delivery(deliver))
