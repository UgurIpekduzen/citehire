"""Online meeting addresses for interviews.

Makes a new, unguessable address for one invitation and tells a link from a
typed place. It does not call the meeting service (the address is only
written into the invitation and the calendar file) and it cannot tell
whether a room is open, who joined it or when it ends: an address has no
expiry.

An address belongs to one request: an invitation and every move of it get
their own, so two candidates never share a room and an earlier address is
left out of the new e-mail. It is made from random bytes only, never from
a name, a pseudonym or an interview number.
"""

import re
import secrets

import config

# One link: a scheme and no white space. A typed place such as "Room 4" is
# not a link; the calendar file carries a link in its URL property as well.
LINK_PATTERN = re.compile(r"https?://\S+")


def new_address() -> str:
    """Return a new meeting address nobody can derive from a candidate."""
    room = secrets.token_urlsafe(config.MEETING_ROOM_BYTES)
    return f"{config.MEETING_HOST}/{room}"


def is_link(text: str) -> bool:
    """Return whether the text is one link (and nothing else)."""
    return LINK_PATTERN.fullmatch(text.strip()) is not None


def is_ours(text: str) -> bool:
    """Return whether the text is an address of the configured host."""
    return text.strip().startswith(f"{config.MEETING_HOST}/")
