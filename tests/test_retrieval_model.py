"""Tests for the state of the retrieval model's files (no model)."""

import hashlib
import io
from pathlib import Path

import pytest

import config
from src.knowledge import retrieval_model

DATA = {"onnx/model.onnx": b"weights", "tokenizer.json": b"{}"}


@pytest.fixture(autouse=True)
def pinned(monkeypatch) -> None:
    """Pin small files in place of the model's."""
    monkeypatch.setattr(
        config,
        "EMBED_FILES",
        {
            name: (hashlib.sha256(b).hexdigest(), len(b))
            for name, b in DATA.items()
        },
    )


def write(folder: Path, data: dict[str, bytes]) -> None:
    """Write files into a folder."""
    for name, body in data.items():
        target = folder / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(body)


def test_no_file_is_missing(tmp_path: Path) -> None:
    assert retrieval_model.state(tmp_path) == "missing"


def test_one_file_of_two_is_missing(tmp_path: Path) -> None:
    write(tmp_path, {"tokenizer.json": b"{}"})
    assert retrieval_model.state(tmp_path) == "missing"


def test_whole_files_are_ready(tmp_path: Path) -> None:
    write(tmp_path, DATA)
    assert retrieval_model.state(tmp_path) == "ready"


def test_another_size_is_damaged(tmp_path: Path) -> None:
    write(tmp_path, {**DATA, "tokenizer.json": b"{}x"})
    assert retrieval_model.state(tmp_path) == "damaged"


def test_the_right_size_with_another_content_is_damaged(
    tmp_path: Path,
) -> None:
    write(tmp_path, {**DATA, "tokenizer.json": b"[]"})
    assert retrieval_model.state(tmp_path) == "damaged"
    assert retrieval_model.damaged_files(tmp_path) == ["tokenizer.json"]


def test_a_changed_file_is_checked_again(tmp_path: Path) -> None:
    write(tmp_path, DATA)
    assert retrieval_model.state(tmp_path) == "ready"
    write(tmp_path, {"tokenizer.json": b"[]"})
    assert retrieval_model.state(tmp_path) == "damaged"


def test_clearing_removes_only_the_damaged_files(tmp_path: Path) -> None:
    write(tmp_path, {**DATA, "tokenizer.json": b"[]"})
    assert retrieval_model.clear_damaged(tmp_path) == ["tokenizer.json"]
    assert not (tmp_path / "tokenizer.json").exists()
    assert (tmp_path / "onnx/model.onnx").exists()
    assert retrieval_model.state(tmp_path) == "missing"


def served(url: str) -> io.BytesIO:
    """Stand in for the model's repository."""
    return io.BytesIO(DATA[url.split(config.EMBED_REVISION + "/")[1]])


def refused(url: str) -> io.BytesIO:
    """Stand in for a network that is down."""
    raise OSError("no network")


def test_the_download_fetches_every_file(tmp_path: Path) -> None:
    write(tmp_path, {"tokenizer.json": b"[]"})
    retrieval_model.download(tmp_path, served)
    assert retrieval_model.state(tmp_path) == "ready"


def test_a_failed_download_exits_one(
    tmp_path: Path, monkeypatch, capsys
) -> None:
    monkeypatch.setattr(config, "EMBED_DIR", tmp_path)
    monkeypatch.setattr("urllib.request.urlopen", refused)
    assert retrieval_model.main() == 1
    assert "no network" in capsys.readouterr().err


def test_pull_model_runs_a_module_that_downloads() -> None:
    """The task once ran a module with no entry and fetched nothing."""
    taskfile = Path(__file__).parents[1] / "Taskfile.yml"
    assert "python -m src.knowledge.retrieval_model" in taskfile.read_text()
    source = Path(retrieval_model.__file__).read_text()
    assert 'if __name__ == "__main__":' in source
