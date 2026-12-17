"""The limits on the size of a CV and of the pool."""

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

import config
from src.api import schemas
from src.api.app import create_app
from src.identity import intake
from src.knowledge import ollama, requirement_match, retrieval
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


def no_embedder(texts: list[str]) -> list[list[float]]:
    raise retrieval.RetrievalError("no model")


def test_a_long_cv_with_no_finder_is_not_sent() -> None:
    result = requirement_match.judge_each(
        [SKILL], LONG, chat=never_asked, embedder=no_embedder
    )
    assert result.calls == 0
    assert result.judgements[0].status == "unknown"


def test_the_note_says_the_cv_was_not_read() -> None:
    result = requirement_match.unreadable([SKILL])
    assert "not read" in result.judgements[0].note


def test_a_cv_over_the_window_is_kept_at_upload(client) -> None:
    reply = client.post("/cvs", json={"text": LONG})
    assert reply.status_code == 200
    assert len(client.get("/cvs").json()) == 1


def test_a_cv_over_the_ceiling_is_refused_at_upload(client) -> None:
    text = "x" * (schemas.MAX_TEXT_CHARS + 1)
    assert client.post("/cvs", json={"text": text}).status_code == 422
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


SEEN: list[str] = []


def recording_chat(messages, schema, seed=0):
    """A chat stand-in that notes what the judge was shown."""
    SEEN.append(messages[1]["content"])
    answer = '{"status": "met", "quote": "Python developer at a firm."}'
    return ollama.ChatResult(answer, 100, 10, 0.1)


def same_vectors(texts):
    """An embedder that puts every text at one point."""
    return [[1.0, 0.0] for _ in texts]


def test_a_long_cv_is_read_in_parts() -> None:
    """The model gets the lines near the requirement, not the whole CV."""
    SEEN.clear()
    result = requirement_match.judge_each(
        [SKILL],
        LONG,
        chat=recording_chat,
        embedder=same_vectors,
        reorder=False,
    )
    assert result.in_parts and result.calls == 1
    assert len(SEEN[0]) < len(LONG) / 4
    assert result.judgements[0].status == "met"
