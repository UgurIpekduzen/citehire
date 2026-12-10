"""The supply chain checks: the repository passes, and mutants fail."""

import copy
import tomllib
from pathlib import Path

from eval import supply_chain as chain

ROOT = Path(__file__).resolve().parent.parent
LOCK = tomllib.loads((ROOT / "uv.lock").read_text(encoding="utf-8"))
DIGEST = "sha256:" + "a" * 64


def test_the_repository_passes_every_offline_check() -> None:
    for check in chain.run_checks():
        assert check.problems == [], (check.id, check.problems[:3])


def test_a_file_without_a_hash_is_found() -> None:
    lock = copy.deepcopy(LOCK)
    package = next(p for p in lock["package"] if "sdist" in p)
    del package["sdist"]["hash"]
    assert any("no sha256" in p for p in chain.lock_problems(lock)[1])


def test_a_package_from_git_is_found() -> None:
    lock = copy.deepcopy(LOCK)
    lock["package"].append({"name": "x", "source": {"git": "https://x/y"}})
    assert any("git" in p for p in chain.lock_problems(lock)[1])


def test_a_registry_over_http_is_found() -> None:
    lock = copy.deepcopy(LOCK)
    package = next(p for p in lock["package"] if "registry" in p["source"])
    package["source"]["registry"] = "http://pypi.example/simple"
    assert any("not https" in p for p in chain.lock_problems(lock)[1])


def test_a_dependency_missing_from_the_lock_is_found() -> None:
    assert chain.unlocked(LOCK, {"not-a-real-package"}) == [
        "not-a-real-package"
    ]


def test_an_image_without_a_digest_is_found() -> None:
    compose = {"services": {"a": {"image": "ollama/ollama:0.24.0"}}}
    assert chain.image_problems(compose)[1] == [
        "ollama/ollama:0.24.0: no digest"
    ]


def test_an_image_without_a_tag_is_found() -> None:
    compose = {"services": {"a": {"image": f"ollama/ollama@{DIGEST}"}}}
    assert any("no tag" in p for p in chain.image_problems(compose)[1])


def test_an_image_with_tag_and_digest_passes() -> None:
    compose = {"services": {"a": {"image": f"ollama/ollama:0.24.0@{DIGEST}"}}}
    assert chain.image_problems(compose)[1] == []


def test_an_action_pinned_by_tag_is_found() -> None:
    text = "- uses: actions/checkout@v4\n"
    assert chain.action_problems(text)[1] == ["actions/checkout@v4"]


def test_an_action_pinned_by_commit_passes() -> None:
    text = f"- uses: actions/checkout@{'b' * 40} # v4\n"
    assert chain.action_problems(text)[1] == []


def test_an_npm_package_without_integrity_is_found() -> None:
    lock = {"packages": {"": {}, "node_modules/x": {"version": "1"}}}
    assert chain.npm_problems(lock)[1] == ["node_modules/x: no integrity hash"]


def test_the_report_names_the_limits() -> None:
    assert "Limits" in chain.report()


def test_a_built_image_is_checked_by_its_base(tmp_path: Path) -> None:
    """The image the file builds is local; its FROM line must be pinned."""
    (tmp_path / "Dockerfile").write_text(
        "FROM python:3.12\n", encoding="utf-8"
    )
    compose = {
        "services": {
            "a": {
                "image": "a:local",
                "build": {"context": ".", "dockerfile": "Dockerfile"},
            }
        }
    }
    assert chain.image_problems(compose, tmp_path)[1] == [
        "python:3.12: no digest"
    ]
    (tmp_path / "Dockerfile").write_text(
        f"FROM python:3.12@{DIGEST}\n", encoding="utf-8"
    )
    assert chain.image_problems(compose, tmp_path) == (1, [])
