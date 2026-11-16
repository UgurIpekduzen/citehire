"""Online meeting addresses for interviews, and the tokens that open them.

Makes a new, unguessable address for one invitation and tells a link from a
typed place. It does not call the meeting service (the address is only
written into the invitation and the calendar file) and it cannot tell
whether a room is open, who joined it or when it ends.

Two modes, by one setting (`config.meeting_server`):

- plain (the default): an address on the public Jitsi Meet service. It has
  no expiry, and whoever opens a room first and signs in is its moderator;
- signed: a room on our own server (docker-compose.yaml, profile `jitsi`)
  and a token for each person. The server lets in only a holder of a token
  made here, for that room and inside its time window, and the token's
  `moderator` claim decides who runs the room: the host's token says yes,
  the candidate's says no (measured on 2026-11-14).

An address belongs to one request: an invitation and every move of it get
their own, so two candidates never share a room and an earlier address is
left out of the new e-mail. It is made from random bytes only, never from
a name, a pseudonym or an interview number. A token carries no name, e-mail
or phone either, only a generic label ("Candidate", "Interviewer"). Tokens
are not stored: they are made again from the request (same room, same time,
same role give the same token), so the e-mail, the calendar file and the
host's link agree without a second copy of a credential. A token cannot be
taken back before it runs out; its window is the only limit.
"""

import base64
import hashlib
import hmac
import json
import re
import secrets
import string
from datetime import datetime, timedelta
from typing import Protocol
from urllib.parse import quote

import config


class Meeting(Protocol):
    """What a token is made from: an invitation, a move or an interview."""

    reason: str
    starts_at: str
    minutes: int
    location: str
    language: str


# One link: a scheme and no white space. A typed place such as "Room 4" is
# not a link; the calendar file carries a link in its URL property as well.
LINK_PATTERN = re.compile(r"https?://\S+")

# The title of the meeting in the room, by language and reason. The room's
# own name is a long random string (nobody can guess it, and that is its
# job): left alone it is what the page shows at the top, so the link carries
# a title for the page to show instead. It names the kind of meeting, never a
# person.
SUBJECTS = {
    "en": {
        "first interview": "First interview",
        "second interview": "Second interview",
        "technical interview": "Technical interview",
        "offer discussion": "Offer discussion",
    },
    "tr": {
        "first interview": "İlk görüşme",
        "second interview": "İkinci görüşme",
        "technical interview": "Teknik görüşme",
        "offer discussion": "Teklif görüşmesi",
    },
}

# The part of a room name that says what kind of meeting it is.
SLUGS = {
    "first interview": "first-interview",
    "second interview": "second-interview",
    "technical interview": "technical-interview",
    "offer discussion": "offer-discussion",
}

# What a person is called in the room: a label, never their name.
LABELS = {
    "en": {"host": "Interviewer", "guest": "Candidate"},
    "tr": {"host": "Görüşen", "guest": "Aday"},
}


def signed() -> bool:
    """Return whether rooms are on our own server with tokens."""
    return config.meeting_server() is not None


def new_address(reason: str = "") -> str:
    """Return a new meeting address nobody can derive from a candidate.

    On our own server the name is the kind of meeting and random letters (see
    config.MEETING_ROOM_LETTERS); lower case, because the server folds a room
    name to lower case and the room of a token has to be the room it opens.
    The public address is one long random string: there the name is the only
    thing that keeps people out.

    Args:
        reason: The kind of meeting, one of the service's reasons.
    """
    server = config.meeting_server()
    if server:
        letters = "".join(
            secrets.choice(string.ascii_lowercase)
            for _ in range(config.MEETING_ROOM_LETTERS)
        )
        return f"{server}/{SLUGS.get(reason, 'interview')}-{letters}"
    room = secrets.token_urlsafe(config.MEETING_ROOM_BYTES)
    return f"{config.MEETING_HOST}/{room}"


def is_link(text: str) -> bool:
    """Return whether the text is one link (and nothing else)."""
    return LINK_PATTERN.fullmatch(text.strip()) is not None


def hosts() -> list[str]:
    """List the hosts an address of ours may be on."""
    server = config.meeting_server()
    return [config.MEETING_HOST, *([server] if server else [])]


def is_ours(text: str) -> bool:
    """Return whether the text is an address on one of our hosts."""
    return any(text.strip().startswith(f"{host}/") for host in hosts())


def on_server(address: str) -> bool:
    """Return whether the address is a room on our own server."""
    server = config.meeting_server()
    return server is not None and address.strip().startswith(f"{server}/")


def window(meeting: Meeting) -> tuple[datetime, datetime]:
    """Return when the room opens and closes for a meeting (UTC)."""
    start = datetime.fromisoformat(meeting.starts_at)
    opens = start - timedelta(minutes=config.MEETING_EARLY_MINUTES)
    closes = start + timedelta(
        minutes=meeting.minutes + config.MEETING_LATE_MINUTES
    )
    return opens, closes


def room_of(address: str) -> str:
    """Return the room name at the end of an address."""
    return address.strip().rpartition("/")[2]


def b64(data: bytes) -> str:
    """Encode bytes as URL-safe base64 without padding (RFC 7515)."""
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def make_token(
    request: Meeting, moderator: bool, secret: str | None = None
) -> str:
    """Make the signed token that lets one person into the room of a request.

    The window opens `MEETING_EARLY_MINUTES` before the meeting and closes
    `MEETING_LATE_MINUTES` after it ends. The same request and role always
    give the same token.

    Args:
        request: The invitation or the move: room (its address), start and
            length, language.
        moderator: True for the host, False for the candidate.
        secret: The signing key; read from the settings when left out.
    """
    key = secret or config.meeting_jwt_secret()
    opens, closes = window(request)
    label = LABELS[request.language]["host" if moderator else "guest"]
    payload = {
        "iss": config.MEETING_JWT_ISSUER,
        "aud": config.MEETING_JWT_AUDIENCE,
        "sub": config.MEETING_JWT_SUBJECT,
        "room": room_of(request.location),
        "nbf": int(opens.timestamp()),
        "exp": int(closes.timestamp()),
        "context": {"user": {"name": label, "moderator": moderator}},
    }
    header = b64(json.dumps({"alg": "HS256", "typ": "JWT"}).encode())
    body = b64(
        json.dumps(payload, sort_keys=True, separators=(",", ":")).encode()
    )
    signature = hmac.new(
        key.encode(), f"{header}.{body}".encode(), hashlib.sha256
    ).digest()
    return f"{header}.{body}.{b64(signature)}"


def link_for(request: Meeting, moderator: bool) -> str:
    """Return the address of a request with the token of one person on it.

    An address that is not on our own server (a typed place, a link of
    another service, the plain public address) is returned as it is.
    """
    address = request.location.strip()
    if not on_server(address):
        return address
    token = make_token(request, moderator)
    return f"{address}?jwt={token}{subject_part(request)}"


def subject_part(meeting: Meeting) -> str:
    """Return the part of a link (after #) that sets the title of the room.

    The page reads `config.subject` from the link's fragment, which is not
    sent to the server; the value is JSON, so the title is quoted.
    """
    title = SUBJECTS[meeting.language].get(meeting.reason)
    if title is None:
        return ""
    return "#config.subject=" + quote(
        json.dumps(title, ensure_ascii=False), safe=""
    )
