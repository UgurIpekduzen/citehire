"""Every note the judgement writes has a text on the candidate card.

The card shows a judgement's note in the language of the screen when
`web/src/lib/note.ts` knows its sentence, and as it came otherwise, so a
Turkish screen showed an English note once (2026-12-10). This test reads
the notes written as a sentence, an f-string or a named constant inside a
`Judgement(...)` call and matches them against the patterns of that file.
A note held in a variable or joined from parts is not seen here.
"""

import ast
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
JUDGEMENT = ROOT / "src" / "knowledge" / "requirement_match.py"
NOTES = ROOT / "web" / "src" / "lib" / "note.ts"
# The position of the note among the arguments of Judgement.
NOTE_ARGUMENT = 3
# An f-string's value stands for a status: the patterns name the statuses.
A_STATUS = "met"


def _constants(tree: ast.Module) -> dict[str, str]:
    """Return the module's string constants by name."""
    found: dict[str, str] = {}
    for node in tree.body:
        if (
            isinstance(node, ast.Assign)
            and len(node.targets) == 1
            and isinstance(node.targets[0], ast.Name)
            and isinstance(node.value, ast.Constant)
            and isinstance(node.value.value, str)
        ):
            found[node.targets[0].id] = node.value.value
    return found


def _text(node: ast.expr, constants: dict[str, str]) -> str | None:
    """Return the sentence a note argument writes, or None for a variable."""
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return node.value
    if isinstance(node, ast.Name):
        return constants.get(node.id)
    if isinstance(node, ast.JoinedStr):
        parts = []
        for value in node.values:
            if isinstance(value, ast.Constant):
                parts.append(str(value.value))
            else:
                parts.append(A_STATUS)
        return "".join(parts)
    return None


def written_notes() -> list[str]:
    """Return the notes written in the Judgement calls of the judgement."""
    tree = ast.parse(JUDGEMENT.read_text(encoding="utf-8"))
    constants = _constants(tree)
    notes = []
    for node in ast.walk(tree):
        if (
            isinstance(node, ast.Call)
            and isinstance(node.func, ast.Name)
            and node.func.id == "Judgement"
            and len(node.args) > NOTE_ARGUMENT
        ):
            text = _text(node.args[NOTE_ARGUMENT], constants)
            if text:
                notes.append(text)
    return notes


def known_patterns() -> list[re.Pattern[str]]:
    """Return the sentence patterns the card translates."""
    source = NOTES.read_text(encoding="utf-8")
    return [
        re.compile(m.group(1))
        for m in re.finditer(r"^\s*\[/(.+?)/, '", source, re.MULTILINE)
    ]


def test_notes_are_found() -> None:
    """The reading finds the notes of the judgement, constants too."""
    notes = written_notes()
    assert "met: named only in a list of skills" in notes
    assert "the quote was limited to one of its pieces" in notes
    assert "met: quote not in CV" in notes


def test_patterns_are_found() -> None:
    """The reading finds the patterns of the card."""
    assert len(known_patterns()) >= 10


def test_every_written_note_is_known() -> None:
    """Each note written in a Judgement call has a text on the card."""
    patterns = known_patterns()
    unknown = [
        note
        for note in written_notes()
        if not any(p.search(note) for p in patterns)
    ]
    assert unknown == []
