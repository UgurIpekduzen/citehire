"""The limits on the size of a CV and of the pool."""

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

import config
from src.api.app import create_app
from src.identity import intake
from src.knowledge import requirement_match
from src.knowledge.job_posting import Requirement
from tests.test_api import KEY, LOOPBACK, fake_extraction

SKILL = Requirement(skill="Python", importance="required", quote="Python")
LONG = "Python developer at a firm. " * 600


@pytest.fixture
def client(tmp_path: Path):
    store = intake.Store(tmp_path / "id.db", KEY)
    app = create_app(store, extractor=fake_extraction)
    with TestClient(app, base_url=LOOPBACK) as test_client:
        yield test_client


def never_asked(*args: object, **kwargs: object) -> None:
    raise AssertionError("the model must not be asked")


def test_a_cv_over_the_window_is_found_too_long() -> None:
    assert requirement_match.too_long(LONG)


def test_a_normal_cv_is_not_too_long() -> None:
    assert not requirement_match.too_long("Python developer, 2019-present.")


def test_a_long_cv_is_not_sent_to_the_model() -> None:
    result = requirement_match.judge_each([SKILL], LONG, chat=never_asked)
    assert result.calls == 0
    assert result.judgements[0].status == "unknown"


def test_the_note_says_the_cv_was_not_read() -> None:
    result = requirement_match.unreadable([SKILL])
    assert "not read" in result.judgements[0].note


def test_a_cv_over_the_window_is_refused_at_upload(client) -> None:
    reply = client.post("/cvs", json={"text": LONG})
    assert reply.status_code == 413
    assert client.get("/cvs").json() == []


def test_a_full_pool_refuses_one_more_cv(
    client, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(config, "MAX_POOL_CVS", 2)
    for text in ("Python developer.", "SQL analyst."):
        assert client.post("/cvs", json={"text": text}).status_code == 200
    reply = client.post("/cvs", json={"text": "Gardener."})
    assert reply.status_code == 409
    assert len(client.get("/cvs").json()) == 2
