"""Style rules that Ruff cannot express."""

import ast
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SOURCE_DIRS = ("src", "tests", "eval", "data")
FUNCTION_NODES = (ast.FunctionDef, ast.AsyncFunctionDef)
# One clear phrase of what is checked; the detail goes in the docstring. The
# longest names of the suite (74 characters, 2026-11-14) read as sentences and
# cut off in the pytest output.
MAX_TEST_NAME = 60


def python_files() -> list[Path]:
    files: list[Path] = []
    for name in SOURCE_DIRS:
        files.extend(sorted((ROOT / name).rglob("*.py")))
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
