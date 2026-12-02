"""Identity given with an upload, and a CV whose identity is uncertain.

A person who uploads or applies can send the name, e-mail and phone in
headers (not in the address, which servers log). A CV the separation is not
sure about does not reach the model until someone types the identity; the
stored identity is never shown for that. The expectations were written
before the routes. Every value is made up.
"""

from pathlib import Path
from urllib.parse import quote

import pytest

from tests.test_api_m2 import TOKEN, Env

NAME, EMAIL, PHONE = "Zerrin Koç", "zerrin.koc@example.com", "0532 201 45 67"
HEADERS = {
    "X-Candidate-Name": quote(NAME),
    "X-Candidate-Email": EMAIL,
    "X-Candidate-Phone": PHONE,
}
# No name at the top: the separation cannot tell whose CV this is.
NAMELESS = "Backend Developer\nSkills: Python\nZerrin wrote the tests\n"
AUTH = {"Authorization": f"Bearer {TOKEN}"}


@pytest.fixture
def env(tmp_path: Path):
    built = Env(tmp_path)
    with built.client:
        yield built
    built.store.close()


def add(env: Env, text: str, headers: dict | None = None):
    """Send a CV as text, with identity headers when given."""
    return env.client.post("/cvs", json={"text": text}, headers=headers or {})


def posting(env: Env) -> str:
    """Make a posting with a confirmed requirement."""
    made = env.client.post("/postings", json={"text": "Python developer."})
    posting_id = made.json()["posting_id"]
    env.client.put(
        f"/postings/{posting_id}/requirements",
        json={"requirements": [{"skill": "Python", "importance": "required"}]},
    )
    return posting_id


def ranked(env: Env, posting_id: str) -> list[str]:
    """The pseudonyms of a ranking."""
    reply = env.client.get(f"/postings/{posting_id}/ranking")
    return [item["pseudonym"] for item in reply.json()["candidates"]]


def content_of(env: Env, pseudonym: str) -> str:
    return env.client.get(f"/cvs/{pseudonym}").json()["content"]


def test_given_identity_is_cut_and_confirmed(env: Env) -> None:
    made = add(env, NAMELESS + "Koçun ekibi\n", HEADERS).json()
    assert made["identity"] == "confirmed"
    content = content_of(env, made["pseudonym"])
    assert "Zerrin" not in content and "Koç" not in content
    assert env.store.has(made["pseudonym"])


def test_reply_and_pool_hold_no_value(env: Env) -> None:
    reply = add(env, NAMELESS, HEADERS)
    listed = env.client.get("/cvs")
    for text in (reply.text, listed.text):
        assert "Zerrin" not in text and EMAIL not in text
    assert listed.json()[0]["identity"] == "confirmed"


def test_uncertain_cv_is_kept_out_of_the_ranking(env: Env) -> None:
    posting_id = posting(env)
    unsure = add(env, NAMELESS).json()
    assert unsure["identity"] == "uncertain"
    assert env.client.get("/cvs").json()[0]["identity"] == "uncertain"
    assert unsure["pseudonym"] not in ranked(env, posting_id)


def test_uncertain_cv_takes_no_question(env: Env) -> None:
    posting_id = posting(env)
    pseudonym = add(env, NAMELESS).json()["pseudonym"]
    reply = env.client.post(
        f"/postings/{posting_id}/candidates/{pseudonym}/questions",
        json={"question": "Python?"},
    )
    assert reply.status_code == 409


def test_typed_identity_confirms_the_cv(env: Env) -> None:
    posting_id = posting(env)
    pseudonym = add(env, NAMELESS).json()["pseudonym"]
    reply = env.client.post(
        f"/cvs/{pseudonym}/identity",
        json={"name": NAME, "email": EMAIL},
        headers=AUTH,
    )
    assert reply.status_code == 200
    assert reply.json() == {"pseudonym": pseudonym, "identity": "confirmed"}
    assert "Zerrin" not in content_of(env, pseudonym)
    assert pseudonym in ranked(env, posting_id)


def test_typing_needs_the_token(env: Env) -> None:
    pseudonym = add(env, NAMELESS).json()["pseudonym"]
    reply = env.client.post(f"/cvs/{pseudonym}/identity", json={"name": NAME})
    assert reply.status_code == 401


def test_typing_for_nobody_is_a_404(env: Env) -> None:
    reply = env.client.post(
        "/cvs/C-00000000/identity", json={"name": NAME}, headers=AUTH
    )
    assert reply.status_code == 404


@pytest.mark.parametrize(
    "value", ("Zerrin%0AKoc", "x" * 200, "%00"), ids=("line", "long", "nul")
)
def test_a_bad_header_is_refused(env: Env, value: str) -> None:
    reply = add(env, NAMELESS, {"X-Candidate-Name": value})
    assert reply.status_code == 422
    assert env.client.get("/cvs").json() == []


def test_browser_may_send_the_headers(env: Env) -> None:
    reply = env.client.options(
        "/cvs/file",
        headers={
            "Origin": "http://localhost:5173",
            "Access-Control-Request-Method": "POST",
            "Access-Control-Request-Headers": "x-candidate-name",
        },
    )
    assert reply.status_code == 200


def apply_for(env: Env, posting_id: str, headers: dict):
    """Send a CV as an application with identity headers."""
    return env.client.post(
        "/cvs",
        params={
            "source": "application",
            "posting_id": posting_id,
            "consent": "3-tr",
        },
        json={"text": NAMELESS},
        headers=headers,
    )


@pytest.mark.parametrize(
    "headers",
    (
        {},
        {"X-Candidate-Name": quote(NAME)},
        {"X-Candidate-Email": EMAIL},
        {"X-Candidate-Name": quote(NAME), "X-Candidate-Email": "nobody"},
    ),
    ids=("nothing", "no e-mail", "no name", "not an address"),
)
def test_an_application_needs_name_and_email(env: Env, headers) -> None:
    """A person who applies says who they are; nothing is kept otherwise."""
    reply = apply_for(env, posting(env), headers)
    assert reply.status_code == 422
    assert env.client.get("/cvs").json() == []


def test_an_application_with_both_is_confirmed(env: Env) -> None:
    reply = apply_for(env, posting(env), HEADERS)
    assert reply.status_code == 200
    assert reply.json()["identity"] == "confirmed"


def test_a_recruiters_cv_needs_no_identity(env: Env) -> None:
    assert add(env, NAMELESS).status_code == 200


def test_a_guessed_cv_can_be_confirmed(env: Env) -> None:
    """A guess may be a job title: a person may type the name over it.

    The typed name is cut from the kept text, the CV becomes confirmed and
    it stays in the ranking.
    """
    posting_id = posting(env)
    made = add(env, "Zerrin Koç\nBackend Developer\nSkills: Python\n").json()
    assert made["identity"] == "guessed"
    pseudonym = made["pseudonym"]
    reply = env.client.post(
        f"/cvs/{pseudonym}/identity",
        json={"name": NAME, "email": EMAIL},
        headers=AUTH,
    )
    assert reply.status_code == 200
    assert env.client.get("/cvs").json()[0]["identity"] == "confirmed"
    assert "Zerrin" not in content_of(env, pseudonym)
    assert pseudonym in ranked(env, posting_id)
