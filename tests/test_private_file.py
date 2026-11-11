import stat
from pathlib import Path

from src import private_file
from src.api.repository import Repository
from src.identity.store import IdentityStore

KEY = "private-file-passphrase-" + "p" * 24


def mode(path: Path) -> int:
    return stat.S_IMODE(path.stat().st_mode)


def test_a_new_file_is_created_empty_and_owner_only(tmp_path: Path) -> None:
    path = tmp_path / "new.db"
    assert private_file.prepare(path) is False
    assert path.read_bytes() == b"" and mode(path) == 0o600


def test_a_file_others_can_read_is_closed(tmp_path: Path) -> None:
    path = tmp_path / "old.db"
    path.write_bytes(b"x")
    path.chmod(0o644)
    assert private_file.prepare(path) is True
    assert mode(path) == 0o600 and path.read_bytes() == b"x"


def test_an_owner_only_file_is_left_alone(tmp_path: Path) -> None:
    path = tmp_path / "ok.db"
    path.write_bytes(b"x")
    path.chmod(0o400)
    assert private_file.prepare(path) is False
    assert mode(path) == 0o400


def test_the_identity_store_file_is_owner_only_new_and_old(
    tmp_path: Path,
) -> None:
    path = tmp_path / "id.db"
    with IdentityStore(path, KEY) as store:
        store.count()
    assert mode(path) == 0o600
    path.chmod(0o644)
    with IdentityStore(path, KEY) as store:
        assert store.count() == 0
    assert mode(path) == 0o600


def test_the_repository_file_is_owner_only_new_and_old(tmp_path: Path) -> None:
    path = tmp_path / "work.db"
    repository = Repository(path, KEY)
    repository.add_cv("C-1", "content")
    repository.close()
    assert mode(path) == 0o600
    path.chmod(0o666)
    reopened = Repository(path, KEY)
    assert reopened.get_cv("C-1") == "content"
    reopened.close()
    assert mode(path) == 0o600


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
        assert all(mode(p) & 0o077 == 0 for p in others)
