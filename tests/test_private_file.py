import os
from pathlib import Path

import pytest

from src import private_file
from src.api.repository import Repository
from src.identity.store import IdentityStore
from tests.permissions import open_to_others

KEY = "private-file-passphrase-" + "p" * 24


@pytest.fixture
def shared(tmp_path: Path) -> Path:
    """A folder whose files others could read, unless closed."""
    folder = tmp_path / "shared"
    folder.mkdir()
    open_to_others(folder)
    return folder


def closed(path: Path) -> bool:
    return not private_file.exposed(path)


def test_a_new_file_is_created_empty_and_owner_only(shared: Path) -> None:
    path = shared / "new.db"
    assert private_file.prepare(path) is False
    assert path.read_bytes() == b"" and closed(path)


def test_a_file_others_can_read_is_closed(tmp_path: Path) -> None:
    path = tmp_path / "old.db"
    path.write_bytes(b"x")
    open_to_others(path)
    assert private_file.exposed(path)
    assert private_file.prepare(path) is True
    assert closed(path) and path.read_bytes() == b"x"


def test_an_owner_only_file_is_left_alone(tmp_path: Path) -> None:
    path = tmp_path / "ok.db"
    path.write_bytes(b"x")
    private_file.restrict(path)
    path.chmod(0o400)
    assert private_file.prepare(path) is False
    assert closed(path) and not os.access(path, os.W_OK)


def test_the_identity_store_file_is_owner_only_new_and_old(
    tmp_path: Path,
) -> None:
    path = tmp_path / "id.db"
    with IdentityStore(path, KEY) as store:
        store.count()
    assert closed(path)
    open_to_others(path)
    with IdentityStore(path, KEY) as store:
        assert store.count() == 0
    assert closed(path)


def test_the_repository_file_is_owner_only_new_and_old(tmp_path: Path) -> None:
    path = tmp_path / "work.db"
    repository = Repository(path, KEY)
    repository.add_cv("C-1", "content")
    repository.close()
    assert closed(path)
    open_to_others(path, 0o666)
    reopened = Repository(path, KEY)
    assert reopened.get_cv("C-1") == "content"
    reopened.close()
    assert closed(path)


def test_a_memory_repository_makes_no_file(tmp_path: Path) -> None:
    Repository().close()
    assert list(tmp_path.iterdir()) == []


def test_the_files_a_database_adds_next_to_itself_are_owner_only(
    tmp_path: Path,
) -> None:
    path = tmp_path / "id.db"
    with IdentityStore(path, KEY) as store:
        store.new_pseudonym()
        others = [p for p in tmp_path.iterdir() if p != path]
        # On Windows such a file takes the folder's access; it is
        # encrypted, and the folder here is the account's own.
        assert all(closed(p) for p in others)
