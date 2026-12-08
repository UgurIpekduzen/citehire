"""The README, the documents behind it and the evaluation index hold.

Links, the result files the index lists and the commands it names are checked
as text; whether a sentence is still true is not seen here.
"""

import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
INDEX = ROOT / "eval" / "README.md"
PAGES = [
    ROOT / "README.md",
    ROOT / "docs" / "usage.md",
    ROOT / "docs" / "architecture.md",
    ROOT / "docs" / "results.md",
    INDEX,
]
LINK = re.compile(r"\]\(([^)\s]+)\)")


def anchors(page: Path) -> set[str]:
    """Return the anchors a page's headings give, as GitHub writes them."""
    titles = re.findall(r"^#+ (.+)$", page.read_text(), flags=re.M)
    return {
        re.sub(r"[^\w\- ]", "", t.lower()).replace(" ", "-") for t in titles
    }


@pytest.mark.parametrize("page", PAGES, ids=lambda p: p.name)
def test_every_link_leads_somewhere(page: Path) -> None:
    for link in LINK.findall(page.read_text()):
        if link.startswith("http"):
            continue
        path, _, anchor = link.partition("#")
        target = (page.parent / path).resolve() if path else page
        assert target.exists(), link
        assert not anchor or anchor in anchors(target), link


def test_the_index_lists_every_result() -> None:
    listed = set(re.findall(r"\(results/(\w+)\.md\)", INDEX.read_text()))
    assert listed == {p.stem for p in (ROOT / "eval" / "results").glob("*.md")}


def test_the_commands_of_the_index_exist() -> None:
    text = INDEX.read_text()
    tasks = (ROOT / "Taskfile.yml").read_text()
    for name in re.findall(r"`task ([\w:-]+)`", text):
        if name != "--list":
            assert f"\n  {name}:\n" in tasks, name
    for module in re.findall(r"`python -m eval\.(\w+)", text):
        assert (ROOT / "eval" / f"{module}.py").exists(), module
