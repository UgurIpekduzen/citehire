"""Kept judgements are used only by the judge that made them."""

from pathlib import Path

import sqlcipher3

from src.api.repository import Repository
from src.knowledge import requirement_match

KEY = "stamp-test-passphrase-" + "k" * 20
RESULT = requirement_match.CvResult(
    judgements=(requirement_match.Judgement("Python", "met", "Python"),),
    calls=1,
    prompt_tokens=10,
    output_tokens=5,
    seconds=0.1,
)


def test_a_judgement_of_the_same_stamp_is_kept(tmp_path: Path) -> None:
    path = tmp_path / "work.db"
    first = Repository(path, KEY, stamp="a")
    first.save_judgement("P-1", "cv", RESULT)
    first.close()
    again = Repository(path, KEY, stamp="a")
    assert again.get_judgement("P-1", "cv") == RESULT
    again.close()


def test_a_judgement_of_another_stamp_is_not_used(tmp_path: Path) -> None:
    path = tmp_path / "work.db"
    old = Repository(path, KEY, stamp="a")
    old.save_judgement("P-1", "cv", RESULT)
    old.close()
    new = Repository(path, KEY, stamp="b")
    assert new.get_judgement("P-1", "cv") is None
    assert new.kept_judgements("P-1") == {}
    new.close()


def test_a_judgement_of_another_stamp_is_deleted(tmp_path: Path) -> None:
    path = tmp_path / "work.db"
    old = Repository(path, KEY, stamp="a")
    old.save_judgement("P-1", "cv", RESULT)
    old.close()
    Repository(path, KEY, stamp="b").close()
    back = Repository(path, KEY, stamp="a")
    assert back.get_judgement("P-1", "cv") is None
    back.close()


def test_a_file_from_before_stamps_opens_and_is_cleaned(
    tmp_path: Path,
) -> None:
    path = tmp_path / "work.db"
    connection = sqlcipher3.connect(str(path))
    connection.execute(f"PRAGMA key = '{KEY}'")
    connection.execute(
        "CREATE TABLE judgement (posting_id TEXT, content_hash TEXT, "
        "result TEXT, PRIMARY KEY (posting_id, content_hash))"
    )
    connection.execute("INSERT INTO judgement VALUES ('P-1', 'h', '{}')")
    connection.commit()
    connection.close()
    repository = Repository(path, KEY, stamp="a")
    rows = repository.connection.execute(
        "SELECT COUNT(*) FROM judgement"
    ).fetchone()
    assert rows[0] == 0
    repository.save_judgement("P-1", "cv", RESULT)
    assert repository.get_judgement("P-1", "cv") == RESULT
    repository.close()


def test_the_default_stamp_is_the_one_of_the_code() -> None:
    from src.knowledge import judgement_stamp

    repository = Repository()
    assert repository.stamp == judgement_stamp.stamp()
    repository.close()


def test_a_row_of_another_stamp_is_not_read_while_open() -> None:
    """The filter on reading holds even before the file is reopened."""
    repository = Repository(stamp="a")
    repository.save_judgement("P-1", "cv", RESULT)
    repository.stamp = "b"
    assert repository.get_judgement("P-1", "cv") is None
    assert repository.kept_judgements("P-1") == {}
    repository.close()
