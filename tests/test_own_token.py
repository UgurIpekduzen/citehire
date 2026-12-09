"""Tests of the API's own token (`src/api/own_token.py`)."""

from pathlib import Path

import pytest

import config
from src import private_file
from src.api import own_token
from tests.permissions import open_to_others


def test_makes_an_owner_only_token(tmp_path: Path) -> None:
    """A missing file gets 64 hex characters, readable by its owner only."""
    path = tmp_path / "data" / "api-token"
    token = own_token.read_or_make(path)
    assert len(token) == 64 and int(token, 16) >= 0
    assert not private_file.exposed(path)
    assert path.read_text().strip() == token


def test_keeps_the_token_it_made(tmp_path: Path) -> None:
    """A second start reads the same token instead of a new one."""
    path = tmp_path / "api-token"
    assert own_token.read_or_make(path) == own_token.read_or_make(path)


def test_replaces_a_token_too_short(tmp_path: Path) -> None:
    """A file with a value under the minimum length gets a new token."""
    path = tmp_path / "api-token"
    path.write_text("short\n")
    token = own_token.read_or_make(path)
    assert len(token) >= config.API_TOKEN_MIN_LENGTH and token != "short"


def test_closes_a_file_others_can_read(tmp_path: Path) -> None:
    """A good token in a file open to others is kept, the file closed."""
    path = tmp_path / "api-token"
    path.write_text("a" * 64 + "\n")
    open_to_others(path)
    assert own_token.read_or_make(path) == "a" * 64
    assert not private_file.exposed(path)


def test_reads_nothing_from_a_missing_file(tmp_path: Path) -> None:
    """Reading a file that is not there answers None."""
    assert own_token.read(tmp_path / "none") is None


def test_main_says_no_token(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """The start step makes the file and prints its length, not the token."""
    path = tmp_path / "api-token"
    monkeypatch.setattr(config, "API_TOKEN_FILE", path)
    monkeypatch.delenv(config.API_TOKEN_VARIABLE, raising=False)
    assert own_token.main() == 0
    token = path.read_text().strip()
    out = capsys.readouterr().out
    assert token not in out and "64 characters" in out


def test_main_leaves_a_set_token_alone(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """With a token in the environment no file is written."""
    path = tmp_path / "api-token"
    monkeypatch.setattr(config, "API_TOKEN_FILE", path)
    monkeypatch.setenv(config.API_TOKEN_VARIABLE, "x" * 40)
    assert own_token.main() == 0
    assert not path.exists()
