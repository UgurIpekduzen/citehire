"""Style rules that Ruff cannot express."""

import ast
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SOURCE_DIRS = ("src", "tests", "eval", "data")
FUNCTION_NODES = (ast.FunctionDef, ast.AsyncFunctionDef)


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
