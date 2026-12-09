"""Tests for making `.env` on the first start."""

from pathlib import Path

from src import env_file, private_file
from tests.permissions import open_to_others


def test_a_missing_file_is_a_copy_of_the_example(tmp_path: Path) -> None:
    """The first start gives the settings of the example."""
    (tmp_path / ".env.example").write_text("A=1\nB=2\n", encoding="utf-8")
    assert env_file.make(tmp_path) is True
    assert (tmp_path / ".env").read_text(encoding="utf-8") == "A=1\nB=2\n"


def test_the_copy_is_closed_to_other_users(tmp_path: Path) -> None:
    """The key goes into it next, so others must not read it."""
    open_to_others(tmp_path)
    (tmp_path / ".env.example").write_text("A=1\n", encoding="utf-8")
    env_file.make(tmp_path)
    assert not private_file.exposed(tmp_path / ".env")


def test_a_file_that_is_there_is_left_alone(tmp_path: Path) -> None:
    """A person's own settings are never overwritten."""
    (tmp_path / ".env.example").write_text("A=1\n", encoding="utf-8")
    (tmp_path / ".env").write_text("MINE=1\n", encoding="utf-8")
    assert env_file.make(tmp_path) is False
    assert (tmp_path / ".env").read_text(encoding="utf-8") == "MINE=1\n"


def test_carriage_returns_of_a_checkout_are_dropped(tmp_path: Path) -> None:
    """An example checked out with CRLF gives a file with line feeds."""
    (tmp_path / ".env.example").write_bytes(b"A=1\r\nB=2\r\n")
    env_file.make(tmp_path)
    assert (tmp_path / ".env").read_bytes() == b"A=1\nB=2\n"
