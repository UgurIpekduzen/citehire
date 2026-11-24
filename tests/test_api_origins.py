"""Where a CV came from: a recruiter or an application for a posting."""

from pathlib import Path

import pytest

from tests.test_api import cv_text
from tests.test_api_m2 import TOKEN, Env

REQUIREMENTS = [{"skill": "Python", "importance": "required"}]


@pytest.fixture
def env(tmp_path: Path):
    built = Env(tmp_path)
    with built.client:
        yield built
    built.store.close()


def open_posting(env: Env) -> str:
    """Make a posting and confirm its requirements, so it is open."""
    made = env.client.post("/postings", json={"text": "Python developer."})
    posting_id = made.json()["posting_id"]
    env.client.put(
        f"/postings/{posting_id}/requirements",
        json={"requirements": REQUIREMENTS},
    )
    return posting_id


def add(env: Env, text: str, **query: str):
    return env.client.post("/cvs", params=query, json={"text": text})


def origins_of(env: Env) -> dict[str, list[tuple[str, str]]]:
    return {
        c["pseudonym"]: [(o["source"], o["posting_id"]) for o in c["origins"]]
        for c in env.client.get("/cvs").json()
    }


def test_a_cv_with_no_query_is_a_recruiters(env: Env) -> None:
    pseudonym = add(env, "Python developer.").json()["pseudonym"]
    assert origins_of(env) == {pseudonym: [("recruiter", "")]}


def test_an_application_names_its_posting(env: Env) -> None:
    posting_id = open_posting(env)
    reply = add(
        env, "Python developer.", source="application", posting_id=posting_id
    )
    assert reply.status_code == 200
    pseudonym = reply.json()["pseudonym"]
    assert origins_of(env) == {pseudonym: [("application", posting_id)]}


def test_an_application_for_no_posting_is_refused(env: Env) -> None:
    reply = add(env, "Python developer.", source="application")
    assert reply.status_code == 422
    assert env.client.get("/cvs").json() == []


def test_a_draft_posting_is_not_open_to_applications(env: Env) -> None:
    made = env.client.post("/postings", json={"text": "Python developer."})
    reply = add(
        env,
        "Python developer.",
        source="application",
        posting_id=made.json()["posting_id"],
    )
    assert reply.status_code == 404


def test_an_unknown_posting_is_a_404(env: Env) -> None:
    reply = add(
        env, "Python developer.", source="application", posting_id="P-NONE"
    )
    assert reply.status_code == 404


def test_a_recruiters_cv_cannot_name_a_posting(env: Env) -> None:
    posting_id = open_posting(env)
    reply = add(env, "Python developer.", posting_id=posting_id)
    assert reply.status_code == 422


def test_an_unknown_source_is_refused(env: Env) -> None:
    assert add(env, "Python developer.", source="friend").status_code == 422


def test_a_bad_posting_id_is_refused(env: Env) -> None:
    reply = add(
        env, "Python developer.", source="application", posting_id="a b;c"
    )
    assert reply.status_code == 422


def test_one_person_applying_twice_has_two_notes(env: Env) -> None:
    first = open_posting(env)
    second = open_posting(env)
    text = cv_text("Ada Example", "ada@example.com", "Python")
    one = add(env, text, source="application", posting_id=first).json()
    two = add(env, text, source="application", posting_id=second).json()
    assert one["pseudonym"] == two["pseudonym"]
    assert two["status"] == "unchanged"
    assert len(env.client.get("/cvs").json()) == 1
    assert origins_of(env)[one["pseudonym"]] == [
        ("application", first),
        ("application", second),
    ]


def test_the_same_way_twice_is_kept_once(env: Env) -> None:
    posting_id = open_posting(env)
    text = cv_text("Ada Example", "ada@example.com", "Python")
    for _ in range(2):
        add(env, text, source="application", posting_id=posting_id)
    (notes,) = origins_of(env).values()
    assert notes == [("application", posting_id)]


def test_a_recruiter_and_an_application_both_show(env: Env) -> None:
    posting_id = open_posting(env)
    text = cv_text("Ada Example", "ada@example.com", "Python")
    add(env, text)
    add(env, text, source="application", posting_id=posting_id)
    (notes,) = origins_of(env).values()
    assert notes == [("recruiter", ""), ("application", posting_id)]


def test_an_erasure_removes_the_notes(env: Env) -> None:
    posting_id = open_posting(env)
    pseudonym = add(
        env, "Python developer.", source="application", posting_id=posting_id
    ).json()["pseudonym"]
    assert env.app.state.services.repository.applicants(posting_id) == {
        pseudonym
    }
    env.client.delete(
        f"/cvs/{pseudonym}",
        params={"erased_by": "test"},
        headers={"Authorization": f"Bearer {TOKEN}"},
    )
    assert env.app.state.services.repository.applicants(posting_id) == set()


def test_the_ranking_can_be_cut_to_the_applicants(env: Env) -> None:
    posting_id = open_posting(env)
    mine = add(env, "Python developer.").json()["pseudonym"]
    applied = add(
        env,
        "Python and SQL developer.",
        source="application",
        posting_id=posting_id,
    ).json()["pseudonym"]
    everyone = env.client.get(f"/postings/{posting_id}/ranking").json()
    cut = env.client.get(
        f"/postings/{posting_id}/ranking", params={"applicants_only": True}
    ).json()
    assert {c["pseudonym"] for c in everyone["candidates"]} == {mine, applied}
    assert {c["pseudonym"]: c["applied"] for c in everyone["candidates"]} == {
        mine: False,
        applied: True,
    }
    assert [c["pseudonym"] for c in cut["candidates"]] == [applied]
    assert cut["applicants"] == everyone["applicants"] == 1


def test_progress_and_the_card_follow_the_cut(env: Env) -> None:
    posting_id = open_posting(env)
    add(env, "Python developer.")
    applied = add(
        env,
        "Python and SQL developer.",
        source="application",
        posting_id=posting_id,
    ).json()["pseudonym"]
    env.client.get(
        f"/postings/{posting_id}/ranking", params={"applicants_only": True}
    )
    progress = env.client.get(
        f"/postings/{posting_id}/progress", params={"applicants_only": True}
    ).json()
    assert progress["total"] == 1
    card = env.client.get(
        f"/postings/{posting_id}/candidates/{applied}/card",
        params={"applicants_only": True},
    ).json()
    assert card["pool_size"] == 1 and card["rank"] == 1
