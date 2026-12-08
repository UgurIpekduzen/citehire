"""The optional name tagger: a second filter after the identity rules.

The rules of `detect.py` miss what they have no pattern for (a name in a
sentence, in lower case, a street address). A small tagger that marks spans
of a text can find some of it. It runs in a server of its own (`tagger/`,
apart from the API, in its own environment) and this module is its client:
it sends the text that the rules have already cleaned, receives spans with
scores, and replaces the spans at or above the threshold by a placeholder.

The tagger is off unless it is switched on (`config.tagger_enabled`). When
it is on and does not answer, `TaggerError` is raised and the CV is refused:
a protection that was switched on is not skipped in silence.

A "person" span whose last word is a word of a job title or a heading
("Oracle Database Administrator", "Scrum Master") is not cut: the model
takes titles for people, and the match reads those lines. A name followed
by its title in one span is left too. A span that holds a line break or a
bracket is not cut either (`usable`), so a name the model marks across two
lines stays.

The values the tagger cuts are not stored: a name that sits in a sentence is
as likely a reference or a colleague as the candidate, so it is dropped with
its placeholder and does not go to the identity record.

What this does not do: find what the model does not know (a name written as
"Last, First" was missed in the trial), guarantee that a cut is an identity
(a job title taken for a name is cut too, at a small rate), or reach the
model's own files: the model lives in the other environment.
"""

import json
import re
import urllib.error
import urllib.request

import config
from src.identity import detect

PLACEHOLDERS = {
    "person": "[NAME]",
    "full address": "[ADDRESS]",
    "date of birth": "[BIRTH]",
}


class TaggerError(Exception):
    """The tagger is switched on and did not give a usable answer."""


def read_token() -> str:
    """Read the token the tagger server wants, from its file."""
    try:
        return config.TAGGER_TOKEN_PATH.read_text(encoding="utf-8").strip()
    except OSError as error:
        raise TaggerError(
            "the identity tagger is on but has no token: install it on "
            "the System page"
        ) from error


def ask(text: str) -> list[dict]:
    """Send a text to the tagger server and return its spans.

    Raises:
        TaggerError: If the server is not reachable, refuses the request or
            answers in a way that is not a list of spans.
    """
    request = urllib.request.Request(
        config.TAGGER_URL,
        data=json.dumps({"text": text}).encode("utf-8"),
        headers={
            "content-type": "application/json",
            "x-tagger-token": read_token(),
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(
            request, timeout=config.TAGGER_TIMEOUT_SECONDS
        ) as reply:
            spans = json.loads(reply.read())["spans"]
    except (urllib.error.URLError, TimeoutError, OSError) as error:
        raise TaggerError(
            "the identity tagger is on but does not answer: start it or "
            "switch it off on the System page"
        ) from error
    except (ValueError, KeyError, TypeError) as error:
        raise TaggerError(
            "the identity tagger gave an unreadable answer"
        ) from error
    if not isinstance(spans, list):
        raise TaggerError("the identity tagger gave an unreadable answer")
    return spans


def is_title(piece: str) -> bool:
    """Tell whether a piece ends in a word of a job title or a heading."""
    words = re.findall(r"[^\W\d_]+", detect.fold(piece))
    return bool(words) and words[-1] in detect.NOT_NAME_FOLDED


def usable(span: dict, text: str) -> bool:
    """Tell whether a span may be cut.

    A span that holds a line break is not a name (the trial saw a city and
    the next line taken together), and one that holds a bracket touches a
    placeholder of the rules: both are left alone, and so is a "person"
    that is a job title (`is_title`).
    """
    piece = text[span["start"] : span["end"]]
    return (
        span["label"] in PLACEHOLDERS
        and 0 <= span["start"] < span["end"] <= len(text)
        and "\n" not in piece
        and "[" not in piece
        and "]" not in piece
        and not (span["label"] == "person" and is_title(piece))
    )


def merged(spans: list[dict]) -> list[dict]:
    """Join the spans that overlap into one, the first one's label kept."""
    out: list[dict] = []
    for span in sorted(spans, key=lambda s: (s["start"], -s["end"])):
        if out and span["start"] < out[-1]["end"]:
            out[-1] = {**out[-1], "end": max(out[-1]["end"], span["end"])}
        else:
            out.append(dict(span))
    return out


def cut(text: str, spans: list[dict], threshold: float) -> str:
    """Replace the spans at or above a threshold with their placeholder.

    The dates of a job or a study inside a span stay (`detect.replace_span`).
    """
    chosen = merged(
        [s for s in spans if s["score"] >= threshold and usable(s, text)]
    )
    for span in reversed(chosen):
        text = detect.replace_span(
            text, span["start"], span["end"], PLACEHOLDERS[span["label"]]
        )
    return text


def apply(text: str) -> str:
    """Return a text with the tagger's cuts made, or unchanged when off."""
    if not config.tagger_enabled():
        return text
    return cut(text, ask(text), config.TAGGER_THRESHOLD)
