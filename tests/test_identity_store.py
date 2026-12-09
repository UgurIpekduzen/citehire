import ast
import re
import sqlite3
import time
from pathlib import Path

import pytest

import config
from eval import identity_cases
from src.identity import detect, intake, store

KEY = "test-passphrase-" + "x" * 24
SRC = Path(__file__).resolve().parent.parent / "src"
# Only these packages may import the store; everyone else uses intake.
ALLOWED = ("identity", "approval")
PLAIN_HEADER = b"SQLite format 3\x00"


def case_record() -> tuple[identity_cases.Case, detect.IdentityRecord]:
    case = identity_cases.make_case("classic", identity_cases.SEED)
    return case, detect.separate(case.text).identity


def open_store(path: Path, key: str = KEY) -> store.IdentityStore:
    return store.IdentityStore(path, key)


GRANT = store.RevealGrant(approved_by="reviewer", reason="invitation")


def test_a_record_comes_back_with_a_grant(tmp_path: Path) -> None:
    case, record = case_record()
    with open_store(tmp_path / "id.db") as s:
        pseudonym = s.add(record)
        assert s.reveal(pseudonym, GRANT) == record
        assert s.count() == 1


def test_the_pseudonym_is_random_and_hides_the_identity(
    tmp_path: Path,
) -> None:
    case, record = case_record()
    with open_store(tmp_path / "id.db") as s:
        first, second = s.add(record), s.add(record)
    assert first != second
    assert re.fullmatch(r"C-[0-9A-F]{8}", first)
    assert case.first.lower() not in first.lower()


def test_the_file_holds_no_identity_in_plain_bytes(tmp_path: Path) -> None:
    case, record = case_record()
    path = tmp_path / "id.db"
    with open_store(path) as s:
        s.add(record)
    raw = path.read_bytes()
    assert not raw.startswith(PLAIN_HEADER)
    assert all(value.encode() not in raw for value in case.canaries())


def test_a_plain_database_would_show_the_values(tmp_path: Path) -> None:
    # The control: without it an empty search above would prove nothing.
    case, record = case_record()
    path = tmp_path / "plain.db"
    connection = sqlite3.connect(path)
    connection.execute("CREATE TABLE t (v TEXT)")
    connection.execute("INSERT INTO t VALUES (?)", (record.name,))
    connection.commit()
    connection.close()
    assert record.name.encode() in path.read_bytes()


def test_a_wrong_passphrase_does_not_open_the_store(tmp_path: Path) -> None:
    path = tmp_path / "id.db"
    open_store(path).close()
    with pytest.raises(store.IdentityStoreError):
        open_store(path, key="another-passphrase-" + "y" * 20)


def test_a_missing_or_short_passphrase_keeps_the_store_closed(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv(config.IDENTITY_KEY_VARIABLE, raising=False)
    with pytest.raises(config.ConfigError, match=config.IDENTITY_KEY_VARIABLE):
        config.identity_db_key()
    monkeypatch.setenv(config.IDENTITY_KEY_VARIABLE, "short")
    with pytest.raises(config.ConfigError, match="at least"):
        config.identity_db_key()
    monkeypatch.setenv(config.IDENTITY_KEY_VARIABLE, KEY)
    assert config.identity_db_key() == KEY


def test_the_config_error_does_not_print_the_passphrase(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv(config.IDENTITY_KEY_VARIABLE, "tiny-secret")
    with pytest.raises(config.ConfigError) as error:
        config.identity_db_key()
    assert "tiny-secret" not in str(error.value)


def test_a_grant_needs_an_approver_and_a_reason() -> None:
    with pytest.raises(ValueError):
        store.RevealGrant(approved_by="", reason="invitation")
    with pytest.raises(ValueError):
        store.RevealGrant(approved_by="reviewer", reason="  ")


def test_every_opening_is_audited_without_identity_values(
    tmp_path: Path,
) -> None:
    case, record = case_record()
    before = time.time()
    with open_store(tmp_path / "id.db") as s:
        pseudonym = s.add(record)
        s.reveal(pseudonym, GRANT)
        log = s.audit_log()
    assert len(log) == 1
    at, logged, approver, reason = log[0]
    assert logged == pseudonym and at >= before
    assert (approver, reason) == ("reviewer", "invitation")
    assert all(value not in str(log) for value in case.canaries())


def test_an_unknown_pseudonym_is_refused_and_not_audited(
    tmp_path: Path,
) -> None:
    with open_store(tmp_path / "id.db") as s:
        with pytest.raises(store.IdentityStoreError):
            s.reveal("C-00000000", GRANT)
        assert s.audit_log() == []


def test_intake_returns_only_the_pseudonym_and_clean_content(
    tmp_path: Path,
) -> None:
    case = identity_cases.make_case("labeled", identity_cases.SEED)
    with open_store(tmp_path / "id.db") as s:
        result = intake.take_in(case.text, s)
        assert identity_cases.remaining(result.content, case) == []
        assert s.reveal(result.pseudonym, GRANT).emails == (case.email,)


def test_find_matches_the_same_person_and_nobody_else(
    tmp_path: Path,
) -> None:
    _, record = case_record()
    with open_store(tmp_path / "id.db") as s:
        pseudonym = s.add(record)
        assert s.find(record) == pseudonym
        shouting = detect.IdentityRecord(
            record.name,
            tuple(e.upper() for e in record.emails),
            record.phones,
            record.links,
        )
        assert s.find(shouting) == pseudonym
        other_email = detect.IdentityRecord(
            record.name, ("someone.else@example.com",), record.phones
        )
        assert s.find(other_email) is None
        # A name alone never matches, even the same name.
        assert s.find(detect.IdentityRecord(record.name)) is None
        assert s.find(detect.IdentityRecord()) is None


def test_intake_gives_the_same_pseudonym_to_the_same_person(
    tmp_path: Path,
) -> None:
    case = identity_cases.make_case("labeled", identity_cases.SEED)
    with open_store(tmp_path / "id.db") as s:
        first = intake.take_in(case.text, s)
        second = intake.take_in(case.text, s)
        assert (first.known, second.known) == (False, True)
        assert second.pseudonym == first.pseudonym
        assert s.count() == 1


def imports_store(tree: ast.AST) -> bool:
    """Tell whether a module imports the identity store."""
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom):
            names = {a.name for a in node.names}
            if node.module == "src.identity.store" or (
                node.module == "src.identity" and "store" in names
            ):
                return True
        if isinstance(node, ast.Import):
            if any(a.name == "src.identity.store" for a in node.names):
                return True
    return False


def boundary_violations(root: Path) -> list[str]:
    """List modules outside the allowed packages that import the store."""
    found = []
    for path in root.rglob("*.py"):
        relative = path.relative_to(root)
        if relative.parts[0] in ALLOWED or len(relative.parts) == 1:
            continue
        if imports_store(ast.parse(path.read_text(encoding="utf-8"))):
            found.append(relative.as_posix())
    return found


def test_no_package_but_identity_and_approval_imports_the_store() -> None:
    assert boundary_violations(SRC) == []


def test_the_boundary_check_catches_an_import(tmp_path: Path) -> None:
    # A planted violation proves the check is not vacuous.
    agents = tmp_path / "agents"
    agents.mkdir()
    (agents / "leaky.py").write_text(
        "from src.identity.store import IdentityStore\n"
    )
    assert boundary_violations(tmp_path) == ["agents/leaky.py"]
    (agents / "leaky.py").write_text("from src.identity import store\n")
    assert boundary_violations(tmp_path) == ["agents/leaky.py"]
