"""Tests for the retrieval model's files and loading (no download)."""

import hashlib
import io
from pathlib import Path

import pytest

import config
from src.knowledge import e5

DATA = {"onnx/model.onnx": b"weights", "tokenizer.json": b"{}"}


def pinned(monkeypatch, data: dict[str, bytes]) -> None:
    """Pin the given bytes as the model's files."""
    monkeypatch.setattr(
        config,
        "EMBED_FILES",
        {
            name: (hashlib.sha256(b).hexdigest(), len(b))
            for name, b in data.items()
        },
    )


class Opener:
    """Stands in for urlopen: serves bytes by file name, notes addresses."""

    def __init__(self, data: dict[str, bytes]) -> None:
        """Keep what each file name serves."""
        self.data = data
        self.asked: list[str] = []

    def __call__(self, url: str):
        """Return a response with the bytes of the file the address names."""
        self.asked.append(url)
        name = next(n for n in self.data if url.endswith(n))
        return io.BytesIO(self.data[name])


def test_the_pins_are_whole_hashes_of_a_revision():
    for sha, size in config.EMBED_FILES.values():
        assert len(sha) == 64 and size > 0
    assert len(config.EMBED_REVISION) == 40


def test_the_address_names_the_pinned_revision():
    url = e5.url_of("tokenizer.json")
    assert config.EMBED_REVISION in url
    assert url.startswith("https://huggingface.co/")


def test_fetch_writes_files_that_match(monkeypatch, tmp_path: Path):
    pinned(monkeypatch, DATA)
    lines = list(e5.fetch(tmp_path, Opener(DATA)))
    assert lines[-1] == {"status": "success"}
    assert e5.is_ready(tmp_path)
    assert (tmp_path / "tokenizer.json").read_bytes() == b"{}"


def test_fetch_deletes_a_file_with_the_wrong_hash(monkeypatch, tmp_path):
    pinned(monkeypatch, DATA)
    bad = {**DATA, "tokenizer.json": b"[]"}
    with pytest.raises(e5.EmbedError):
        list(e5.fetch(tmp_path, Opener(bad)))
    assert not (tmp_path / "tokenizer.json").exists()
    assert not (tmp_path / "tokenizer.json.part").exists()


def test_fetch_skips_files_that_are_there(monkeypatch, tmp_path):
    pinned(monkeypatch, DATA)
    list(e5.fetch(tmp_path, Opener(DATA)))
    opener = Opener(DATA)
    list(e5.fetch(tmp_path, opener))
    assert opener.asked == []


def test_a_missing_file_is_not_ready(monkeypatch, tmp_path):
    pinned(monkeypatch, DATA)
    assert not e5.is_ready(tmp_path)


def test_loading_without_files_is_an_error(tmp_path):
    with pytest.raises(e5.EmbedError):
        e5.Embedder(tmp_path)


def test_loading_a_damaged_file_is_an_error(monkeypatch, tmp_path):
    pinned(monkeypatch, DATA)
    for name, body in DATA.items():
        target = tmp_path / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(body + b"x")
    with pytest.raises(e5.EmbedError):
        e5.Embedder(tmp_path)


@pytest.mark.skipif(not e5.is_ready(), reason="the model is not downloaded")
def test_a_text_gives_a_unit_vector():
    vector = e5.embed(["passage: Built APIs in Python"])[0]
    assert abs(sum(x * x for x in vector) - 1.0) < 1e-6
    assert len(vector) == 384
