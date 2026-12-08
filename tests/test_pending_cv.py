"""A newer CV an application brings for a person already in the pool.

It waits apart until a person takes it in place of the kept CV or turns
it down; nothing that ranks, shows a card or asks the model reads it
before. Every value is made up.
"""

from pathlib import Path

import pytest

from tests.test_api_m2 import AUTH, Env
from tests.test_api_origins import apply_to, open_posting

ADA = "Ada Example\nada@example.com\nData analyst. Skills: SQL."
NEWER = "Ada Example\nada@example.com\nSales manager. Skills: Excel."


@pytest.fixture
def env(tmp_path: Path):
    built = Env(tmp_path)
    with built.client:
        yield built
    built.store.close()


def waiting(env: Env) -> str:
    """Apply twice with two texts; return the person's pseudonym."""
    pseudonym = apply_to(env, ADA, open_posting(env)).json()["pseudonym"]
    apply_to(env, NEWER, open_posting(env))
    return pseudonym


def decide(env: Env, pseudonym: str, take: bool, headers=AUTH):
    return env.client.post(
        f"/cvs/{pseudonym}/pending", json={"take": take}, headers=headers
    )


def test_a_newer_cv_waits_apart(env: Env) -> None:
    """The pool, the CV route and the model's texts hold the kept CV."""
    pseudonym = waiting(env)
    repository = env.app.state.services.repository
    assert "Sales manager" not in repository.cvs()[pseudonym]
    assert "Sales manager" not in env.client.get(f"/cvs/{pseudonym}").text
    (listed,) = env.client.get("/cvs").json()
    assert listed["pending_cv"] is True


def test_the_two_texts_are_shown_with_the_token(env: Env) -> None:
    """Both texts come back, identity-free."""
    pseudonym = waiting(env)
    shown = env.client.get(f"/cvs/{pseudonym}/pending", headers=AUTH)
    assert shown.status_code == 200
    body = shown.json()
    assert "Data analyst" in body["content"]
    assert "Sales manager" in body["newer"]
    assert "ada@example.com" not in shown.text
    assert "Ada Example" not in shown.text


@pytest.mark.parametrize("method", ["GET", "POST"])
def test_the_pending_routes_need_the_token(env: Env, method: str) -> None:
    """Without the token neither route answers."""
    pseudonym = waiting(env)
    reply = env.client.request(
        method, f"/cvs/{pseudonym}/pending", json={"take": True}
    )
    assert reply.status_code == 401


def test_a_taken_cv_replaces_the_kept_one(env: Env) -> None:
    """Taken, the newer text is the CV and no longer waits."""
    pseudonym = waiting(env)
    assert decide(env, pseudonym, True).json() == {
        "pseudonym": pseudonym,
        "taken": True,
    }
    assert "Sales manager" in env.client.get(f"/cvs/{pseudonym}").text
    assert env.client.get("/cvs").json()[0]["pending_cv"] is False


def test_a_turned_down_cv_is_forgotten(env: Env) -> None:
    """Turned down, the kept CV stays and nothing waits."""
    pseudonym = waiting(env)
    decide(env, pseudonym, False)
    assert "Data analyst" in env.client.get(f"/cvs/{pseudonym}").text
    shown = env.client.get(f"/cvs/{pseudonym}/pending", headers=AUTH)
    assert shown.status_code == 404


def test_nothing_waiting_is_a_404(env: Env) -> None:
    """A person with no newer CV, and an unknown one, answer 404."""
    pseudonym = apply_to(env, ADA, open_posting(env)).json()["pseudonym"]
    assert decide(env, pseudonym, True).status_code == 404
    assert decide(env, "C-nobody", True).status_code == 404


def test_the_same_text_leaves_nothing_waiting(env: Env) -> None:
    """An application with the kept text again brings nothing new."""
    pseudonym = apply_to(env, ADA, open_posting(env)).json()["pseudonym"]
    apply_to(env, ADA, open_posting(env))
    assert env.client.get("/cvs").json()[0]["pending_cv"] is False
    assert decide(env, pseudonym, True).status_code == 404


def test_a_later_newer_cv_replaces_the_waiting_one(env: Env) -> None:
    """One text waits for a person: the latest application's."""
    pseudonym = waiting(env)
    latest = "Ada Example\nada@example.com\nTeacher. Skills: Biology."
    apply_to(env, latest, open_posting(env))
    shown = env.client.get(f"/cvs/{pseudonym}/pending", headers=AUTH)
    assert "Teacher" in shown.json()["newer"]


def test_an_erasure_forgets_the_waiting_cv(env: Env) -> None:
    """Erasing the person removes the text that waited too."""
    pseudonym = waiting(env)
    env.client.delete(
        f"/cvs/{pseudonym}", params={"erased_by": "recruiter"}, headers=AUTH
    )
    repository = env.app.state.services.repository
    assert repository.get_pending(pseudonym) is None


def test_the_card_says_a_newer_cv_waits(env: Env) -> None:
    """The card is the kept CV's and carries the flag."""
    posting_id = open_posting(env)
    pseudonym = apply_to(env, ADA, posting_id).json()["pseudonym"]
    apply_to(env, NEWER, open_posting(env))
    card = env.client.get(
        f"/postings/{posting_id}/candidates/{pseudonym}/card"
    )
    assert card.status_code == 200
    assert card.json()["pending_cv"] is True
