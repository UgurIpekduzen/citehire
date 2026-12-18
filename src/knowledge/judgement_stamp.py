"""The stamp that says which judge made a kept judgement.

The API keeps the judgements of a CV for a posting so the model is not asked
twice. A judgement is the product of the model, its prompt, the rules in
code that read and correct the model's answer (years counted from the dates,
a list of skills lowered, a protected line left out, a quote that must be in
the CV) and the way the text is cut and sent. When any of these changes, a
kept judgement is out of date and must not be used.

The stamp joins the model name, its pinned digest and `JUDGEMENT_VERSION`.
The digest is the pinned one of `config.py`, not one read from the server:
the stamp then needs no server, and the preflight already stops the system
when the server's build differs from the pinned one.

`JUDGEMENT_VERSION` is raised by hand. To keep it from being forgotten,
`tests/test_judgement_version.py` fixes a digest of the code that makes a
judgement (`GUARDED`, with comments and docstrings left out, so formatting
and wording do not count). A change to that code fails the test until the
version is raised and the digest in the test is updated.

What this does not do: notice a change outside the guarded files that moves
a judgement (a new rule in another module), or tell a change that does not
move any judgement from one that does: the guard errs on the side of asking.
"""

import ast
import hashlib
from pathlib import Path

import config

# Raise it whenever the code in `GUARDED` changes in a way that can change a
# judgement (a prompt, a threshold, a rule, the output schema); a change that
# cannot (a log line, a rename) also asks for it, and raising it only costs
# the model time of judging the pool again.
JUDGEMENT_VERSION = 20

ROOT = Path(__file__).resolve().parent.parent.parent
# The code a judgement passes through, from the prompt to the last rule.
GUARDED = (
    "src/knowledge/requirement_match.py",
    "src/knowledge/retrieval.py",
    "src/knowledge/e5.py",
    "src/knowledge/padding.py",
    "src/knowledge/experience.py",
    "src/knowledge/ollama.py",
    "src/sections.py",
    "src/guardrails/protected.py",
    "src/guardrails/categories.yaml",
)


def stamp() -> str:
    """Return the stamp of the judge this code and configuration make."""
    return f"{config.LLM_MODEL}@{config.LLM_MODEL_DIGEST}#v{JUDGEMENT_VERSION}"


def without_docstrings(tree: ast.AST) -> ast.AST:
    """Drop the docstrings of a tree, so their wording is not counted."""
    for node in ast.walk(tree):
        body = getattr(node, "body", None)
        if (
            isinstance(node, ast.Module | ast.FunctionDef | ast.ClassDef)
            and body
            and isinstance(body[0], ast.Expr)
            and isinstance(body[0].value, ast.Constant)
            and isinstance(body[0].value.value, str)
        ):
            node.body = body[1:] or [ast.Pass()]
    return tree


def source_digest() -> str:
    """Return a digest of the guarded code, blind to comments and layout."""
    parts = []
    for name in GUARDED:
        text = (ROOT / name).read_text(encoding="utf-8")
        if name.endswith(".py"):
            text = ast.dump(without_docstrings(ast.parse(text)))
        parts.append(f"{name}\n{text}")
    return hashlib.sha256("\n".join(parts).encode("utf-8")).hexdigest()
