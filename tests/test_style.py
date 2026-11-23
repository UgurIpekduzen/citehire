"""Style rules that Ruff cannot express."""

import ast
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SOURCE_DIRS = ("src", "tests", "eval", "data", "tagger", "apply_sim")
# Environments made by the project's tasks (the tagger's packages, a trial's)
# are not the project's code.
ENVIRONMENTS = (".venv", "site-packages")
FUNCTION_NODES = (ast.FunctionDef, ast.AsyncFunctionDef)
# One clear phrase of what is checked; the detail goes in the docstring. The
# longest names of the suite (74 characters, 2026-11-14) read as sentences and
# cut off in the pytest output.
MAX_TEST_NAME = 60


def python_files() -> list[Path]:
    files: list[Path] = []
    for name in SOURCE_DIRS:
        files.extend(
            f
            for f in sorted((ROOT / name).rglob("*.py"))
            if not any(part in ENVIRONMENTS for part in f.parts)
        )
    files.extend(sorted(ROOT.glob("*.py")))
    return files


def nested_definitions(tree: ast.AST) -> list[ast.AST]:
    """Return function definitions placed inside another function."""
    found: list[ast.AST] = []
    for outer in ast.walk(tree):
        if not isinstance(outer, FUNCTION_NODES):
            continue
        for node in ast.walk(outer):
            if node is not outer and isinstance(node, FUNCTION_NODES):
                found.append(node)
    return found


def test_no_nested_function_definitions() -> None:
    offenders: list[str] = []
    for path in python_files():
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in nested_definitions(tree):
            offenders.append(f"{path.relative_to(ROOT)}:{node.lineno}")
    assert not offenders, f"nested function definitions: {offenders}"


def test_detector_flags_nested_definition() -> None:
    source = "def outer():\n    def inner():\n        pass\n"
    assert len(nested_definitions(ast.parse(source))) == 1
    assert nested_definitions(ast.parse("def only():\n    pass\n")) == []


def long_test_names(tree: ast.AST) -> list[ast.AST]:
    """Return test functions whose name is over MAX_TEST_NAME characters."""
    return [
        node
        for node in ast.walk(tree)
        if isinstance(node, FUNCTION_NODES)
        and node.name.startswith("test_")
        and len(node.name) > MAX_TEST_NAME
    ]


def test_test_names_stay_short() -> None:
    offenders: list[str] = []
    for path in sorted((ROOT / "tests").rglob("*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in long_test_names(tree):
            offenders.append(f"{path.relative_to(ROOT)}:{node.lineno}")
    assert not offenders, f"test names over {MAX_TEST_NAME}: {offenders}"


def test_detector_flags_a_long_test_name() -> None:
    long_name = "test_" + "x" * MAX_TEST_NAME
    assert len(long_test_names(ast.parse(f"def {long_name}(): pass"))) == 1
    assert long_test_names(ast.parse("def test_short(): pass")) == []


# A Jira key belongs to the commit message (the Refs footer) and to Jira, not
# to a file: the code outlives the task, and a reader of a comment should get
# the reason in words, not a number to look up (decided 2026-11-15). The
# documents of the repository are covered too; TASKS.md, ARCHIVE.md and
# CLAUDE.md are not in the repository and list tasks by key on purpose.
JIRA_KEY = re.compile(r"\b(?:CITE|RAI)-\d+")
CODE_SUFFIXES = {".py", ".ts", ".tsx", ".css", ".yaml", ".yml", ".md"}
CODE_DIRS = (
    "src",
    "tests",
    "eval",
    "docs",
    "web/src",
    "web/tour",
    ".github",
    "tagger",
    "apply_sim",
)


LOCAL_NOTES = {"TASKS.md", "ARCHIVE.md", "CLAUDE.md"}


def code_and_config_files() -> list[Path]:
    files: list[Path] = []
    for name in CODE_DIRS:
        files.extend(
            f
            for f in sorted((ROOT / name).rglob("*"))
            if f.is_file() and f.suffix in CODE_SUFFIXES
        )
    files.extend(
        f
        for f in sorted(ROOT.glob("*"))
        if f.is_file()
        and (f.suffix in CODE_SUFFIXES or f.name == ".env.example")
        and f.name not in LOCAL_NOTES
    )
    return files


def jira_keys_in(text: str) -> list[str]:
    """Return the Jira keys written in a text."""
    return JIRA_KEY.findall(text)


def test_no_jira_keys_in_code_or_config() -> None:
    offenders: list[str] = []
    for path in code_and_config_files():
        text = path.read_text(encoding="utf-8")
        for number, line in enumerate(text.splitlines(), start=1):
            if jira_keys_in(line):
                offenders.append(f"{path.relative_to(ROOT)}:{number}")
    assert not offenders, f"Jira keys in files: {offenders}"


def test_detector_flags_a_jira_key() -> None:
    # Built from parts: a written key here would fail the test above.
    first, second = "CITE" + "-12", "RAI" + "-3"
    assert jira_keys_in(f"done in {first} and {second}") == [first, second]
    assert jira_keys_in("a cite-12 or a WRITE-9 is not one") == []
