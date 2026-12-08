"""A person sets a candidate aside for a posting, and takes them back."""

from pathlib import Path

import pytest

from src.api.repository import Repository
from tests.test_api_m2 import AUTH, KEY, Env, erase


@pytest.fixture
def env(tmp_path: Path):
    built = Env(tmp_path)
    with built.client:
        yield built
    built.store.close()


def reserve(env: Env, posting_id: str, pseudonym: str, **body):
    """PUT a reserve with Deniz as the person unless the body says another."""
    headers = body.pop("headers", AUTH)
    given = {"reserved_by": "recruiter"} | body
    return env.client.put(
        f"/postings/{posting_id}/candidates/{pseudonym}/reserve",
        json=given,
        headers=headers,
    )


def unreserve(env: Env, posting_id: str, pseudonym: str):
    """DELETE the reserve of a candidate."""
    return env.client.delete(
        f"/postings/{posting_id}/candidates/{pseudonym}/reserve",
        headers=AUTH,
    )


def ranked(env: Env, posting_id: str) -> list[dict]:
    """The ranking's candidates."""
    return env.client.get(f"/postings/{posting_id}/ranking").json()[
        "candidates"
    ]


def card(env: Env, posting_id: str, pseudonym: str) -> dict:
    """The card of one candidate."""
    return env.client.get(
        f"/postings/{posting_id}/candidates/{pseudonym}/card"
    ).json()


def test_a_reserve_shows_on_ranking_and_card(env: Env) -> None:
    """The ranking and the card carry who, when and the note."""
    posting_id, (first, second, *_) = env.fill()
    reply = reserve(env, posting_id, second, note="No AWS; look again later.")
    assert reply.status_code == 200
    kept = reply.json()
    assert kept["reserved_by"] == "recruiter"
    assert kept["note"] == "No AWS; look again later."
    assert kept["reserved_at"]
    after = {c["pseudonym"]: c for c in ranked(env, posting_id)}
    assert after[second]["reserve"] == kept
    assert after[first]["reserve"] is None
    assert card(env, posting_id, second)["reserve"] == kept
    assert card(env, posting_id, first)["reserve"] is None


def test_a_reserve_changes_no_score_or_rank(env: Env) -> None:
    """Setting aside is a view for people, not a part of the score."""
    posting_id, pseudonyms = env.fill()
    shown = ("pseudonym", "rank", "score", "coverage")
    before = [{k: c[k] for k in shown} for c in ranked(env, posting_id)]
    for pseudonym in pseudonyms:
        reserve(env, posting_id, pseudonym)
    after = [{k: c[k] for k in shown} for c in ranked(env, posting_id)]
    assert after == before


def test_a_reserve_is_for_one_posting(env: Env) -> None:
    """The same candidate is not set aside for another posting."""
    posting_id, (pseudonym, *_) = env.fill()
    other = env.fill([])[0]
    reserve(env, posting_id, pseudonym)
    assert all(c["reserve"] is None for c in ranked(env, other))


def test_a_reserve_is_taken_back(env: Env) -> None:
    """DELETE takes the candidate out; a second DELETE finds nothing."""
    posting_id, (pseudonym, *_) = env.fill()
    reserve(env, posting_id, pseudonym)
    gone = unreserve(env, posting_id, pseudonym)
    assert gone.json() == {"pseudonym": pseudonym, "removed": True}
    assert card(env, posting_id, pseudonym)["reserve"] is None
    again = unreserve(env, posting_id, pseudonym)
    assert again.json()["removed"] is False


def test_a_second_reserve_replaces_the_first(env: Env) -> None:
    """Putting it again keeps the newest person and note only."""
    posting_id, (pseudonym, *_) = env.fill()
    reserve(env, posting_id, pseudonym, note="first")
    reserve(env, posting_id, pseudonym, reserved_by="manager", note="")
    kept = card(env, posting_id, pseudonym)["reserve"]
    assert kept["reserved_by"] == "manager"
    assert kept["note"] == ""


def test_a_reserve_needs_the_token(env: Env) -> None:
    """Without the API token nothing is kept."""
    posting_id, (pseudonym, *_) = env.fill()
    reply = reserve(env, posting_id, pseudonym, headers={})
    assert reply.status_code == 401
    assert card(env, posting_id, pseudonym)["reserve"] is None


def test_a_reserve_needs_a_role(env: Env) -> None:
    """A name that is no role is refused."""
    posting_id, (pseudonym, *_) = env.fill()
    reply = reserve(env, posting_id, pseudonym, reserved_by="Mallory")
    assert reply.status_code == 422
    assert card(env, posting_id, pseudonym)["reserve"] is None


@pytest.mark.parametrize(
    "note",
    [
        "call jane.doe@example.com",
        "two\nlines",
        "hidden​mark",
    ],
)
def test_a_reserve_note_is_scanned(env: Env, note: str) -> None:
    """A note with identity, a line break or a hidden mark is refused."""
    posting_id, (pseudonym, *_) = env.fill()
    reply = reserve(env, posting_id, pseudonym, note=note)
    assert reply.status_code == 422
    assert card(env, posting_id, pseudonym)["reserve"] is None


def test_a_reserve_needs_a_known_cv(env: Env) -> None:
    """An unknown candidate or posting is 404."""
    posting_id, _ = env.fill()
    assert reserve(env, posting_id, "C-NOBODY").status_code == 404
    assert reserve(env, "P-NOTHING", "C-NOBODY").status_code == 404


def test_an_erasure_removes_the_reserve(tmp_path: Path) -> None:
    """Erasing a candidate leaves no reserve row behind."""
    repository = Repository(tmp_path / "work.db", KEY)
    built = Env(tmp_path, repository=repository)
    with built.client:
        posting_id, (pseudonym, *_) = built.fill()
        reserve(built, posting_id, pseudonym)
        assert erase(built, pseudonym).status_code == 200
        assert repository.reserves(posting_id) == {}
    built.store.close()
