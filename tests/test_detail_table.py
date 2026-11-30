"""Keep the interface's table of API error sentences true to the API.

web/src/lib/detail.ts translates the English `detail` of the API's refusals
by matching their text. If a sentence is reworded here and not there, the
screen quietly goes back to showing English. The web container cannot see
this code, so the check lives on this side.
"""

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TABLE = ROOT / "web" / "src" / "lib" / "detail.ts"
SOURCES = (
    "api/app.py",
    "knowledge/ocr.py",
    "identity/tagger.py",
    "approval/service.py",
    "approval/invitation.py",
    "approval/schedule.py",
)


def sources() -> str:
    return "\n".join(
        (ROOT / "src" / name).read_text(encoding="utf-8") for name in SOURCES
    )


def exact_sentences() -> list[str]:
    text = TABLE.read_text(encoding="utf-8")
    block = text.split("const EXACT", 1)[1].split("\n}\n", 1)[0]
    return re.findall(r"^\s*'(.+?)':\s*'common\.detail", block, re.M)


def test_the_table_has_its_sentences() -> None:
    assert len(exact_sentences()) == 26


def test_every_exact_sentence_is_still_worded_so_in_the_api() -> None:
    code = sources()
    missing = [s for s in exact_sentences() if s not in code]
    assert missing == []


def test_the_pattern_sentences_are_still_worded_so_in_the_api() -> None:
    code = sources()
    fragments = [
        "is listed twice",
        "years wait for a person's check on the candidate card",
        "the identity tagger is on but does not answer",
        "the identity tagger is on but has no token",
        "the identity tagger gave an unreadable answer",
        "touches a protected attribute",
        "minutes must be from",
        "is longer than",
        "looks like it holds identity",
        "no request {request_id}",
        "was already decided",
        "was already used",
        "no interview {interview_id}",
        "is cancelled",
        "already has a change waiting",
        "has already started",
        "the meeting must be within working hours",
        "the meeting overlaps the lunch break",
        "the meeting overlaps another interview",
        "the working day must end after it starts",
        "the lunch break must be inside the working day",
        "the time zone is not known",
        "the meeting falls on a holiday",
        "the meeting falls on a day off",
        "the meeting must end by",
        "on a short day",
        "a special day needs a name",
        "a short day needs an end time",
        "a holiday has no end time",
        "a special day is a holiday or a short day",
        "at least one working day is needed",
        "no special day on this date",
        "an official holiday cannot be changed",
        "the e-mail could not be sent: ",
    ]
    assert [f for f in fragments if f not in code] == []
