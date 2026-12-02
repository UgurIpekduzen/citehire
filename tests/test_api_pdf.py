"""The CV file endpoint: types, limits, errors and the identity gate."""

from functools import partial
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

import config
from eval import identity_cases
from src.api.app import create_app
from src.api.repository import Repository
from src.identity import intake
from src.knowledge import ocr
from tests.test_api import (
    KEY,
    LOOPBACK,
    POSTING,
    QuotingJudge,
    fake_extraction,
)
from tests.test_ocr import pdf_of, text_pdf

FORMS = ("application/x-www-form-urlencoded", "text/plain")


class Page:
    """A page reader that gives a fixed text and counts its calls."""

    def __init__(self, text: str) -> None:
        self.text = text
        self.calls = 0

    def __call__(self, png: bytes) -> str:
        self.calls += 1
        return self.text


def nothing() -> None:
    """Stands for unloading the OCR model."""


class Env:
    """An API over a temporary store with a stand-in page reader."""

    def __init__(self, tmp_path: Path, text: str) -> None:
        self.store = intake.Store(tmp_path / "id.db", KEY)
        self.page = Page(text)
        self.app = create_app(
            self.store,
            extractor=fake_extraction,
            judge=QuotingJudge(),
            repository=Repository(),
            read_files=partial(
                ocr.read_many, read_page=self.page, unload=nothing
            ),
        )
        self.client = TestClient(self.app, base_url=LOOPBACK)

    def send(self, data: bytes, kind: str = "application/pdf"):
        return self.client.post(
            "/cvs/file", content=data, headers={"Content-Type": kind}
        )

    def close(self) -> None:
        self.client.close()
        self.store.close()


CASE = identity_cases.make_case("classic", identity_cases.SEED)


@pytest.fixture
def env(tmp_path: Path):
    built = Env(tmp_path, CASE.text)
    yield built
    built.close()


def test_a_scanned_pdf_is_read_and_added(env: Env) -> None:
    reply = env.send(pdf_of(2))
    assert reply.status_code == 200
    body = reply.json()
    assert body["status"] == "added" and body["pages"] == 2
    assert env.page.calls == 4


def test_the_identity_of_a_file_is_separated(env: Env) -> None:
    pseudonym = env.send(pdf_of(1)).json()["pseudonym"]
    content = env.client.get(f"/cvs/{pseudonym}").json()["content"]
    for value in (CASE.name, CASE.email, *CASE.phones, CASE.link):
        assert value not in content


def test_the_same_file_twice_is_one_candidate(env: Env) -> None:
    first = env.send(pdf_of(1)).json()
    second = env.send(pdf_of(1)).json()
    assert second["pseudonym"] == first["pseudonym"]
    assert second["status"] == "unchanged"
    assert len(env.client.get("/cvs").json()) == 1


def test_a_pdf_with_a_text_layer_is_read_by_the_model(tmp_path: Path) -> None:
    env = Env(tmp_path, "unused")
    reply = env.send(text_pdf(CASE.text))
    env.close()
    assert reply.status_code == 200
    assert env.page.calls == 2


@pytest.mark.parametrize("kind", FORMS)
def test_a_type_a_form_can_send_is_refused(env: Env, kind: str) -> None:
    assert env.send(pdf_of(1), kind).status_code == 415


def test_a_file_that_is_not_a_cv_is_a_clear_422(env: Env) -> None:
    reply = env.send(b"just some text, not a CV file")
    assert reply.status_code == 422
    assert "not a PDF, PNG or JPEG" in reply.json()["detail"]


def test_a_broken_pdf_is_a_422_without_a_model_call(env: Env) -> None:
    reply = env.send(b"%PDF-1.7 broken")
    assert reply.status_code == 422 and env.page.calls == 0


def test_a_file_over_the_ceiling_is_a_413(
    env: Env, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(config, "OCR_MAX_FILE_BYTES", 500)
    assert env.send(pdf_of(1)).status_code == 413
    assert env.page.calls == 0


def test_too_many_pages_is_a_422(
    env: Env, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(config, "OCR_MAX_PAGES", 1)
    assert env.send(pdf_of(2)).status_code == 422


def test_a_text_too_long_for_the_model_is_a_413(tmp_path: Path) -> None:
    env = Env(tmp_path, "word " * 40_000)
    reply = env.send(pdf_of(1))
    env.close()
    assert reply.status_code == 413


def test_a_file_with_no_text_is_a_422(tmp_path: Path) -> None:
    env = Env(tmp_path, "   ")
    reply = env.send(pdf_of(1))
    env.close()
    assert reply.status_code == 422
    assert "no text" in reply.json()["detail"]


def test_an_error_does_not_carry_the_cv_text(tmp_path: Path) -> None:
    env = Env(tmp_path, CASE.text)
    reply = env.send(b"%PDF-1.7 " + CASE.text.encode())
    env.close()
    assert CASE.name not in reply.text


def test_the_pool_ceiling_applies_to_files(
    env: Env, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(config, "MAX_POOL_CVS", 0)
    assert env.send(pdf_of(1)).status_code == 409


def test_a_foreign_page_cannot_send_a_file_without_asking(env: Env) -> None:
    reply = env.client.options(
        "/cvs/file",
        headers={
            "Origin": "https://evil.example",
            "Access-Control-Request-Method": "POST",
            "Access-Control-Request-Headers": "content-type",
        },
    )
    assert "access-control-allow-origin" not in reply.headers


def test_a_model_that_fails_is_a_503(tmp_path: Path) -> None:
    env = Env(tmp_path, "x")
    env.page.__class__ = FailingPage
    reply = env.send(pdf_of(1))
    env.close()
    assert reply.status_code == 503


class FailingPage(Page):
    """A page reader whose model server does not answer."""

    def __call__(self, png: bytes) -> str:
        raise ocr.OcrError("the OCR model did not give a usable answer")


class Skipping(Page):
    """Reads a top part with lines the whole page's text does not hold."""

    def __call__(self, png: bytes) -> str:
        self.calls += 1
        if self.calls % 2:
            return self.text
        return "Warehouse planning lead\nCustoms paperwork owner\ncut li"


def read_in_part(env: Env) -> str:
    """Make the next uploads come out as read in part."""
    env.page.__class__ = Skipping
    env.page.calls = 0
    reply = env.send(pdf_of(1))
    assert reply.status_code == 200
    assert reply.json()["partly_read"] is True
    return reply.json()["pseudonym"]


def listed(env: Env) -> dict[str, bool]:
    return {
        c["pseudonym"]: c["partly_read"] for c in env.client.get("/cvs").json()
    }


def test_a_cv_read_in_part_is_marked(env: Env) -> None:
    pseudonym = read_in_part(env)
    assert listed(env) == {pseudonym: True}


def test_a_cv_read_whole_is_not_marked(env: Env) -> None:
    reply = env.send(pdf_of(1))
    assert reply.json()["partly_read"] is False
    assert listed(env) == {reply.json()["pseudonym"]: False}


def test_a_later_whole_reading_clears_the_mark(env: Env) -> None:
    pseudonym = read_in_part(env)
    env.page.__class__ = Page
    assert env.send(pdf_of(1)).json()["partly_read"] is False
    assert listed(env) == {pseudonym: False}


APART = "\n\n- Built the release process\n\n2018 - 2020\n2015 - 2017"


def apart_listed(env: Env) -> dict[str, bool]:
    return {
        c["pseudonym"]: c["dates_apart"] for c in env.client.get("/cvs").json()
    }


def test_dates_left_apart_mark_the_cv(env: Env) -> None:
    """Ranges after the duties leave the jobs with no years."""
    env.page.text = CASE.text + APART
    reply = env.send(pdf_of(1))
    assert reply.json()["dates_apart"] is True
    assert apart_listed(env) == {reply.json()["pseudonym"]: True}


def test_the_card_carries_dates_apart(env: Env) -> None:
    """The card says the years may be unknown, as the pool does."""
    env.page.text = CASE.text + APART
    pseudonym = env.send(pdf_of(1)).json()["pseudonym"]
    posting = env.client.post("/postings", json={"text": POSTING}).json()
    url = f"/postings/{posting['posting_id']}/candidates/{pseudonym}/card"
    assert env.client.get(url).json()["dates_apart"] is True
    env.page.text = CASE.text
    env.send(pdf_of(1))
    assert env.client.get(url).json()["dates_apart"] is False


def test_a_later_reading_clears_dates_apart(env: Env) -> None:
    env.page.text = CASE.text + APART
    pseudonym = env.send(pdf_of(1)).json()["pseudonym"]
    env.page.text = CASE.text
    assert env.send(pdf_of(1)).json()["dates_apart"] is False
    assert apart_listed(env) == {pseudonym: False}
