"""The version of the judge is raised when the code that judges changes.

`judgement_stamp.GUARDED` lists the code a judgement passes through. When
it changes, this test fails until `JUDGEMENT_VERSION` is raised (so kept
judgements made by the old code are not used) and the pair below is updated.
"""

import ast

from src.knowledge import judgement_stamp

# (version, digest of the guarded code) at the last change of the judge.
RECORDED = (
    16,
    "8e46ba249ea479429498302ac730ee090bb57de11f5c27dd637d5b5c423ddd9f",
)


def test_the_version_is_raised_with_the_judging_code() -> None:
    """Fails when the guarded code changed: raise the version, then update."""
    assert (
        judgement_stamp.JUDGEMENT_VERSION,
        judgement_stamp.source_digest(),
    ) == RECORDED


def test_the_digest_ignores_a_docstring_and_a_comment() -> None:
    plain = ast.parse("def f():\n    return 1\n")
    worded = ast.parse(
        'def f():\n    """Words."""\n    # a note\n    return 1\n'
    )
    assert ast.dump(judgement_stamp.without_docstrings(worded)) == ast.dump(
        judgement_stamp.without_docstrings(plain)
    )


def test_the_digest_sees_a_changed_threshold() -> None:
    before = ast.parse("LIMIT = 4\n")
    after = ast.parse("LIMIT = 3\n")
    assert ast.dump(before) != ast.dump(after)


def test_the_stamp_names_the_model_digest_and_the_version() -> None:
    stamp = judgement_stamp.stamp()
    assert stamp.endswith(f"#v{judgement_stamp.JUDGEMENT_VERSION}")
    assert "@" in stamp and stamp.startswith("qwen3")
