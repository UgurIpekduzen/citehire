"""One CV of a posting is judged once, however many ask for it."""

import threading
from types import SimpleNamespace

import pytest

from src.api import app
from src.api.one_at_a_time import OneAtATime
from src.api.repository import Repository
from src.knowledge import job_posting, ranking, requirement_match
from src.knowledge.job_posting import Requirement

POSTING = "We need Python."
CV = "Skills: Python and SQL for reporting."
PYTHON = Requirement(skill="Python", importance="required", quote="Python")
SQL = Requirement(skill="SQL", importance="required", quote="SQL")


class SlowJudge:
    """A stand-in model that answers only when the test lets it."""

    def __init__(self) -> None:
        self.calls = 0
        self.entered = threading.Event()
        self.answer = threading.Event()

    def __call__(self, requirements: list[Requirement], cv: str):
        self.calls += 1
        self.entered.set()
        self.answer.wait(5)
        judgement = requirement_match.Judgement("Python", "met", "Python")
        return requirement_match.CvResult((judgement,), 1, 1, 1, 0.1)


def setup() -> tuple[app.PostingJudge, SlowJudge, str, str]:
    """A posting that asks for Python and one CV in the pool."""
    repository = Repository()
    posting_id = repository.add_posting(
        POSTING, job_posting.Extraction(None, (PYTHON,), (), (), 1, 1, 0.1)
    )
    repository.add_cv("C-0", CV)
    model = SlowJudge()
    services = SimpleNamespace(
        repository=repository, judge=model, judging=OneAtATime()
    )
    judge = app.PostingJudge(posting_id, services)
    return judge, model, posting_id, ranking.judged_text(POSTING, CV)


def test_a_second_request_waits_for_the_answer() -> None:
    judge, model, _, text = setup()
    found: list = []
    asked = [
        threading.Thread(
            target=lambda: found.append(judge([PYTHON], text)), daemon=True
        )
        for _ in range(2)
    ]
    asked[0].start()
    assert model.entered.wait(5)
    asked[1].start()
    asked[1].join(0.2)
    assert asked[1].is_alive()
    model.answer.set()
    for thread in asked:
        thread.join(5)
    assert model.calls == 1
    assert len(found) == 2 and found[0] == found[1]


def test_a_replaced_list_stops_the_old_request() -> None:
    judge, model, posting_id, text = setup()
    judge.services.repository.replace_requirements(posting_id, [SQL])
    with pytest.raises(app.RequirementsChangedError):
        judge([PYTHON], text)
    assert model.calls == 0


def test_an_answer_to_an_old_list_is_not_kept() -> None:
    """The list is replaced while the model is still at work."""
    judge, _, posting_id, text = setup()
    repository = judge.services.repository
    result = requirement_match.CvResult((), 1, 1, 1, 0.1)
    repository.replace_requirements(posting_id, [SQL])
    repository.save_if_held(posting_id, text, result, [PYTHON])
    assert repository.get_judgement(posting_id, text) is None


def test_a_cv_that_copies_the_posting_counts_as_done() -> None:
    """The row is kept for the judged text, so progress must look there."""
    judge, model, posting_id, _ = setup()
    repository = judge.services.repository
    sentence = "We are looking for a person who knows Python well."
    copied = f"Built data pipelines in Python. {sentence}"
    repository.add_cv("C-1", copied)
    text = ranking.judged_text(sentence, copied)
    assert text != copied
    other = repository.add_posting(
        sentence, job_posting.Extraction(None, (PYTHON,), (), (), 1, 1, 0.1)
    )
    model.answer.set()
    app.PostingJudge(other, judge.services)([PYTHON], text)
    judge.services.measures = None
    progress = app.read_progress(other, judge.services)
    assert (progress.done, progress.total) == (1, 2)
