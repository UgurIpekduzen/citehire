"""No judgement outlives the text it was made from; no model runs."""

from pathlib import Path
from types import SimpleNamespace

import pytest

from src.api import app
from src.api.one_at_a_time import OneAtATime
from src.api.repository import Repository, hash_of
from src.knowledge import job_posting, ranking, requirement_match
from tests.test_api import GIVEN
from tests.test_api import POSTING as POSTING_TEXT
from tests.test_api_m2 import AUTH, Env

SENTENCE = "You will build and run our data services every single day."
POSTING = f"Backend developer. {SENTENCE}"
CV = f"Developer: Python.\n{SENTENCE}"
KEY = "erasure-passphrase-" + "e" * 24


def result(quote: str) -> requirement_match.CvResult:
    judgement = requirement_match.Judgement("Python", "met", quote)
    return requirement_match.CvResult((judgement,), 1, 1, 1, 0.1)


def filled(repository: Repository, *cvs: str) -> str:
    """A posting with each CV added and judged as the ranking judges it."""
    posting_id = repository.add_posting(
        POSTING, job_posting.Extraction(None, (), (), (), 1, 1, 0.1)
    )
    for number, content in enumerate(cvs):
        repository.add_cv(f"C-{number}", content)
        judged = ranking.judged_text(POSTING, content)
        repository.save_judgement(posting_id, judged, result("Python"))
    return posting_id


def rows(repository: Repository) -> list[str]:
    found = repository.connection.execute(
        "SELECT content_hash FROM judgement"
    ).fetchall()
    return sorted(row[0] for row in found)


def test_the_judged_text_differs_from_the_cv() -> None:
    """Else the other tests would not try the fault."""
    assert ranking.judged_text(POSTING, CV) != CV


@pytest.mark.parametrize("content", [CV, "Developer: Python."])
def test_deleting_a_cv_leaves_no_judgement(content: str) -> None:
    repository = Repository()
    filled(repository, content)
    assert rows(repository)
    assert repository.delete_cv("C-0")
    assert rows(repository) == []


def test_another_cv_keeps_its_judgement() -> None:
    repository = Repository()
    filled(repository, CV, "Analyst: SQL.")
    repository.delete_cv("C-0")
    assert rows(repository) == [hash_of("Analyst: SQL.")]


def test_a_shared_text_keeps_the_row_the_other_needs() -> None:
    repository = Repository()
    filled(repository, CV, CV)
    repository.delete_cv("C-0")
    assert len(rows(repository)) == 1
    repository.delete_cv("C-1")
    assert rows(repository) == []


def test_changed_content_drops_the_old_judgement() -> None:
    """Confirming an identity cuts a name out of the kept text."""
    repository = Repository()
    filled(repository, "Qorvin writes Python.")
    repository.replace_content("C-0", "[NAME] writes Python.")
    assert rows(repository) == []


def test_a_cv_added_again_drops_the_old_judgement() -> None:
    repository = Repository()
    filled(repository, CV)
    repository.add_cv("C-0", "Developer: Go.")
    assert rows(repository) == []


def test_adding_another_cv_keeps_judgements() -> None:
    repository = Repository()
    filled(repository, CV)
    repository.add_cv("C-9", "Analyst: SQL.")
    assert len(rows(repository)) == 1


def test_rows_left_behind_go_when_the_file_opens(tmp_path: Path) -> None:
    """Rows an earlier version left are cleared without being asked for."""
    path = tmp_path / "work.db"
    first = Repository(path, KEY)
    posting_id = filled(first, CV)
    first.save_judgement(posting_id, "an erased text", result("secret"))
    assert len(rows(first)) == 2
    first.close()
    again = Repository(path, KEY)
    assert len(rows(again)) == 1
    again.close()


class ErasingJudge:
    """Judges a CV that is erased while the model is still at work."""

    def __init__(self, repository: Repository) -> None:
        self.repository = repository

    def __call__(self, requirements: list, cv: str):
        self.repository.delete_cv("C-0")
        return result("Python")


def test_a_cv_erased_while_judged_leaves_nothing() -> None:
    repository = Repository()
    posting_id = filled(repository)
    repository.add_cv("C-0", CV)
    services = SimpleNamespace(
        repository=repository,
        judge=ErasingJudge(repository),
        judging=OneAtATime(),
    )
    judge = app.PostingJudge(posting_id, services)
    judge([], ranking.judged_text(POSTING, CV))
    assert rows(repository) == []


def test_a_judgement_of_a_held_cv_is_kept() -> None:
    repository = Repository()
    posting_id = filled(repository)
    repository.add_cv("C-0", CV)
    judged = ranking.judged_text(POSTING, CV)
    repository.save_if_held(posting_id, judged, result("Python"), [])
    assert rows(repository) == [hash_of(judged)]


def test_erasure_through_the_api_leaves_no_row(tmp_path: Path) -> None:
    """The case it was found with, on 2026-11-30."""
    env = Env(tmp_path)
    with env.client:
        posting = env.client.post(
            "/postings", json={"text": f"{POSTING_TEXT} {SENTENCE}"}
        ).json()["posting_id"]
        pseudonym = env.client.post(
            "/cvs", json={"text": CV}, headers=GIVEN
        ).json()["pseudonym"]
        env.client.get(f"/postings/{posting}/ranking")
        repository = env.app.state.services.repository
        assert rows(repository)
        gone = env.client.delete(
            f"/cvs/{pseudonym}",
            params={"erased_by": "recruiter"},
            headers=AUTH,
        )
        assert gone.is_success and rows(repository) == []
    env.store.close()
