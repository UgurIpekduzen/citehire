"""An application that matches a person already in the pool.

Whoever applies gives a name and an e-mail address, and nothing proves the
address is theirs. Such an application must not replace the CV kept for
the person nor bring a code that erases them (a red team of 2026-12-02 did
both with a name and an address; `eval/redteam_gate.py`, whose expectations
were written before the code). Every value is made up.
"""

from pathlib import Path

import pytest

from src.api.repository import Repository
from tests.test_api_m2 import Env
from tests.test_api_origins import apply_to, open_posting, withdraw

ADA = "Ada Example\nada@example.com\nData analyst. Skills: SQL."
OTHER = "Ada Example\nada@example.com\nSales manager. Skills: Excel."


@pytest.fixture
def env(tmp_path: Path):
    built = Env(tmp_path)
    with built.client:
        yield built
    built.store.close()


def kept_cv(env: Env, pseudonym: str) -> str | None:
    return env.app.state.services.repository.get_cv(pseudonym)


def applicants(env: Env, posting_id: str) -> set[str]:
    return env.app.state.services.repository.applicants(posting_id)


def test_a_matched_application_keeps_the_cv(env: Env) -> None:
    """Another text under the same name and address changes nothing."""
    first = apply_to(env, ADA, open_posting(env)).json()
    before = kept_cv(env, first["pseudonym"])
    again = apply_to(env, OTHER, open_posting(env)).json()
    assert again["pseudonym"] == first["pseudonym"]
    assert again["status"] == "kept"
    assert kept_cv(env, first["pseudonym"]) == before


def test_a_matched_code_takes_back_one_application(env: Env) -> None:
    """The second code removes its own note; the person stays."""
    one, two = open_posting(env), open_posting(env)
    first = apply_to(env, ADA, one).json()
    code = apply_to(env, OTHER, two).json()["withdraw_code"]
    assert withdraw(env, code).status_code == 200
    assert kept_cv(env, first["pseudonym"]) is not None
    assert applicants(env, one) == {first["pseudonym"]}
    assert applicants(env, two) == set()
    assert env.store.has(first["pseudonym"])


def test_a_recruiters_cv_is_not_erased_by_a_code(env: Env) -> None:
    """An application matching a recruiter's CV gets a code of its own."""
    added = env.client.post("/cvs", json={"text": ADA}).json()
    code = apply_to(env, OTHER, open_posting(env)).json()["withdraw_code"]
    withdraw(env, code)
    assert kept_cv(env, added["pseudonym"]) is not None
    assert env.store.has(added["pseudonym"])


def test_a_taken_back_code_is_used_up(env: Env) -> None:
    """The same code a second time answers as an unknown one."""
    apply_to(env, ADA, open_posting(env))
    code = apply_to(env, OTHER, open_posting(env)).json()["withdraw_code"]
    withdraw(env, code)
    assert withdraw(env, code).status_code == 404


def test_the_first_code_still_erases_after_a_match(env: Env) -> None:
    """The person's own first code erases them and every application."""
    one, two = open_posting(env), open_posting(env)
    first = apply_to(env, ADA, one).json()
    apply_to(env, OTHER, two)
    withdraw(env, first["withdraw_code"])
    assert kept_cv(env, first["pseudonym"]) is None
    assert applicants(env, two) == set()


def test_a_match_leaves_the_identity_status(env: Env) -> None:
    """The status the person's CV holds is not set by an application."""
    first = apply_to(env, ADA, open_posting(env)).json()
    repository = env.app.state.services.repository
    repository.set_identity_status(first["pseudonym"], "uncertain")
    again = apply_to(env, OTHER, open_posting(env)).json()
    assert again["identity"] == "uncertain"
    assert repository.identity_statuses()[first["pseudonym"]] == "uncertain"


def test_later_notes_of_an_old_file_reach_themselves(
    tmp_path: Path,
) -> None:
    """A file from before the column: only a first note erases a person."""
    path = tmp_path / "work.db"
    key = "k" * 40
    first = Repository(path, key)
    first.connection.execute("DROP TABLE cv_origin")
    first.connection.execute(
        "CREATE TABLE cv_origin (pseudonym TEXT NOT NULL, source TEXT NOT "
        "NULL, posting_id TEXT NOT NULL DEFAULT '', added_at TEXT NOT NULL, "
        "consent TEXT NOT NULL DEFAULT '', withdraw_code TEXT NOT NULL "
        "DEFAULT '', PRIMARY KEY (pseudonym, source, posting_id))"
    )
    first.connection.executemany(
        "INSERT INTO cv_origin VALUES (?, 'application', ?, 'then', '', ?)",
        [("C-1", "P-1", "codeone"), ("C-1", "P-2", "codetwo")],
    )
    first.connection.commit()
    first.close()
    again = Repository(path, key)
    assert again.withdrawal_of("codeone").whole
    assert not again.withdrawal_of("codetwo").whole
    again.close()
