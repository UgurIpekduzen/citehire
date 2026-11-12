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
SOURCES = ("api/app.py", "approval/service.py", "approval/invitation.py")


def sources() -> str:
    return "\n".join(
        (ROOT / "src" / name).read_text(encoding="utf-8") for name in SOURCES
    )


def exact_sentences() -> list[str]:
    text = TABLE.read_text(encoding="utf-8")
    block = text.split("const EXACT", 1)[1].split("\n}\n", 1)[0]
    return re.findall(r"^\s*'(.+?)':\s*'common\.detail", block, re.M)


def test_the_table_has_its_sentences() -> None:
    assert len(exact_sentences()) == 7


def test_every_exact_sentence_is_still_worded_so_in_the_api() -> None:
    code = sources()
    missing = [s for s in exact_sentences() if s not in code]
    assert missing == []


def test_the_pattern_sentences_are_still_worded_so_in_the_api() -> None:
    code = sources()
    fragments = [
        "is listed twice",
        "touches a protected attribute",
        "minutes must be from",
        "is longer than",
        "looks like it holds identity",
        "no request {request_id}",
        "was already decided",
        "was already used",
        "the e-mail could not be sent: ",
    ]
    assert [f for f in fragments if f not in code] == []
