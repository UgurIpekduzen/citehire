"""Where a CV came from, the consent it carries and its withdrawal."""

import hashlib
from pathlib import Path

import pytest

from src.api.repository import Repository
from tests.test_api import GIVEN, cv_text
from tests.test_api_m2 import TOKEN, Env

REQUIREMENTS = [{"skill": "Python", "importance": "required"}]
ADA = cv_text("Ada Example", "ada@example.com", "Python")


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


def identity_of(text: str) -> dict[str, str]:
    """The identity headers of a person who applies with this text.

    ADA and the like name their person on top, with the address under it; a
    one-line CV is given a name and an address of its own, so that two
    different texts are two people.
    """
    lines = text.split("\n")
    if len(lines) > 1 and "@" in lines[1]:
        return {"X-Candidate-Name": lines[0], "X-Candidate-Email": lines[1]}
    mark = hashlib.sha256(text.encode()).hexdigest()[:8]
    return {**GIVEN, "X-Candidate-Email": f"p{mark}@example.com"}


def add(env: Env, text: str, **query: str):
    """Send a CV; an application, and a nameless text, carry an identity."""
    named = "\n" in text and query.get("source") != "application"
    return env.client.post(
        "/cvs",
        params=query,
        json={"text": text},
        headers={} if named else identity_of(text),
    )


def apply_to(env: Env, text: str, posting_id: str, consent: str = "2-tr"):
    """Send a CV as an application with a consent version."""
    return add(
        env,
        text,
        source="application",
        posting_id=posting_id,
        consent=consent,
    )


def origins_of(env: Env) -> dict[str, list[tuple[str, str]]]:
    return {
        c["pseudonym"]: [(o["source"], o["posting_id"]) for o in c["origins"]]
        for c in env.client.get("/cvs").json()
    }


def repository_of(env: Env) -> Repository:
    return env.app.state.services.repository


def test_a_cv_with_no_query_is_a_recruiters(env: Env) -> None:
    pseudonym = add(env, "Python developer.").json()["pseudonym"]
    assert origins_of(env) == {pseudonym: [("recruiter", "")]}


def test_an_application_names_its_posting(env: Env) -> None:
    posting_id = open_posting(env)
    reply = apply_to(env, "Python developer.", posting_id)
    assert reply.status_code == 200
    pseudonym = reply.json()["pseudonym"]
    assert origins_of(env) == {pseudonym: [("application", posting_id)]}


def test_an_application_for_no_posting_is_refused(env: Env) -> None:
    reply = add(env, "Python developer.", source="application", consent="2-tr")
    assert reply.status_code == 422
    assert env.client.get("/cvs").json() == []


def test_a_draft_posting_is_not_open_to_applications(env: Env) -> None:
    made = env.client.post("/postings", json={"text": "Python developer."})
    reply = apply_to(env, "Python developer.", made.json()["posting_id"])
    assert reply.status_code == 404


def test_an_unknown_posting_is_a_404(env: Env) -> None:
    assert apply_to(env, "Python developer.", "P-NONE").status_code == 404


def test_a_recruiters_cv_cannot_name_a_posting(env: Env) -> None:
    posting_id = open_posting(env)
    reply = add(env, "Python developer.", posting_id=posting_id)
    assert reply.status_code == 422


def test_an_unknown_source_is_refused(env: Env) -> None:
    assert add(env, "Python developer.", source="friend").status_code == 422


def test_a_bad_posting_id_is_refused(env: Env) -> None:
    assert apply_to(env, "Python developer.", "a b;c").status_code == 422


def test_one_person_applying_twice_has_two_notes(env: Env) -> None:
    first = open_posting(env)
    second = open_posting(env)
    one = apply_to(env, ADA, first).json()
    two = apply_to(env, ADA, second).json()
    assert one["pseudonym"] == two["pseudonym"]
    assert two["status"] == "unchanged"
    assert len(env.client.get("/cvs").json()) == 1
    assert origins_of(env)[one["pseudonym"]] == [
        ("application", first),
        ("application", second),
    ]


def test_the_same_way_twice_is_kept_once(env: Env) -> None:
    posting_id = open_posting(env)
    for _ in range(2):
        apply_to(env, ADA, posting_id)
    (notes,) = origins_of(env).values()
    assert notes == [("application", posting_id)]


def test_a_recruiter_and_an_application_both_show(env: Env) -> None:
    posting_id = open_posting(env)
    add(env, ADA)
    apply_to(env, ADA, posting_id)
    (notes,) = origins_of(env).values()
    assert notes == [("recruiter", ""), ("application", posting_id)]


def test_an_erasure_removes_the_notes(env: Env) -> None:
    posting_id = open_posting(env)
    pseudonym = apply_to(env, "Python developer.", posting_id).json()[
        "pseudonym"
    ]
    assert repository_of(env).applicants(posting_id) == {pseudonym}
    env.client.delete(
        f"/cvs/{pseudonym}",
        params={"erased_by": "recruiter"},
        headers={"Authorization": f"Bearer {TOKEN}"},
    )
    assert repository_of(env).applicants(posting_id) == set()


def test_the_ranking_can_be_cut_to_the_applicants(env: Env) -> None:
    posting_id = open_posting(env)
    mine = add(env, "Python developer.").json()["pseudonym"]
    applied = apply_to(env, "Python and SQL developer.", posting_id).json()[
        "pseudonym"
    ]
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
    applied = apply_to(env, "Python and SQL developer.", posting_id).json()[
        "pseudonym"
    ]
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


# The consent an application carries.


def test_an_application_without_consent_is_refused(env: Env) -> None:
    posting_id = open_posting(env)
    reply = add(
        env,
        "Python developer.",
        source="application",
        posting_id=posting_id,
    )
    assert reply.status_code == 422
    assert env.client.get("/cvs").json() == []


def test_a_recruiters_cv_carries_no_consent(env: Env) -> None:
    assert add(env, "Python developer.", consent="2-tr").status_code == 422


def test_a_bad_consent_label_is_refused(env: Env) -> None:
    posting_id = open_posting(env)
    assert apply_to(env, ADA, posting_id, "2 tr;<x>").status_code == 422


def test_the_consent_version_is_kept_and_shown(env: Env) -> None:
    posting_id = open_posting(env)
    apply_to(env, ADA, posting_id, "2-tr")
    (cv,) = env.client.get("/cvs").json()
    assert cv["origins"][0]["consent"] == "2-tr"


def test_a_later_application_keeps_the_latest_consent(env: Env) -> None:
    posting_id = open_posting(env)
    apply_to(env, ADA, posting_id, "1-tr")
    apply_to(env, ADA, posting_id, "2-en")
    (cv,) = env.client.get("/cvs").json()
    assert [o["consent"] for o in cv["origins"]] == ["2-en"]


# The code to withdraw and the withdrawal itself.


def withdraw(env: Env, code: str):
    return env.client.post("/applications/withdraw", json={"code": code})


def test_the_first_application_returns_a_code(env: Env) -> None:
    posting_id = open_posting(env)
    reply = apply_to(env, ADA, posting_id).json()
    assert len(reply["withdraw_code"]) >= 12


def test_a_second_application_returns_no_code(env: Env) -> None:
    posting_id = open_posting(env)
    first = apply_to(env, ADA, posting_id).json()
    again = apply_to(env, ADA, posting_id).json()
    assert first["withdraw_code"] and "withdraw_code" not in again


def test_a_recruiters_cv_has_no_code(env: Env) -> None:
    assert "withdraw_code" not in add(env, ADA).json()


def test_no_listing_shows_a_code(env: Env) -> None:
    posting_id = open_posting(env)
    code = apply_to(env, ADA, posting_id).json()["withdraw_code"]
    shown = [
        env.client.get("/cvs").text,
        env.client.get(f"/postings/{posting_id}/ranking").text,
    ]
    assert all(code not in text for text in shown)


def test_a_code_erases_the_person_without_a_token(env: Env) -> None:
    posting_id = open_posting(env)
    reply = apply_to(env, ADA, posting_id).json()
    assert env.store.has(reply["pseudonym"])
    done = withdraw(env, reply["withdraw_code"])
    assert done.status_code == 200 and done.json() == {"withdrawn": True}
    assert reply["pseudonym"] not in done.text
    assert env.client.get("/cvs").json() == []
    assert not env.store.has(reply["pseudonym"])
    assert repository_of(env).applicants(posting_id) == set()


def test_a_used_code_and_an_unknown_one_answer_alike(env: Env) -> None:
    posting_id = open_posting(env)
    code = apply_to(env, ADA, posting_id).json()["withdraw_code"]
    withdraw(env, code)
    again = withdraw(env, code)
    unknown = withdraw(env, "NotACodeAtAll")
    assert (again.status_code, again.json()) == (
        unknown.status_code,
        unknown.json(),
    )
    assert again.status_code == 404


def test_a_withdrawal_erases_every_application_of_the_person(
    env: Env,
) -> None:
    first = open_posting(env)
    second = open_posting(env)
    code = apply_to(env, ADA, first).json()["withdraw_code"]
    apply_to(env, ADA, second)
    withdraw(env, code)
    repository = repository_of(env)
    assert repository.applicants(first) == set()
    assert repository.applicants(second) == set()


def test_a_withdrawal_leaves_the_other_people_alone(env: Env) -> None:
    posting_id = open_posting(env)
    other = cv_text("Bo Sample", "bo@example.com", "Python")
    kept = apply_to(env, other, posting_id).json()["pseudonym"]
    code = apply_to(env, ADA, posting_id).json()["withdraw_code"]
    withdraw(env, code)
    assert [c["pseudonym"] for c in env.client.get("/cvs").json()] == [kept]


def test_the_erasure_is_recorded_as_the_candidates(env: Env) -> None:
    posting_id = open_posting(env)
    reply = apply_to(env, ADA, posting_id).json()
    withdraw(env, reply["withdraw_code"])
    rows = env.store.erasures()
    assert [(r[1], r[2]) for r in rows] == [
        (reply["pseudonym"], "candidate (withdrawal)")
    ]


def test_a_recruiters_note_cannot_be_withdrawn_with_a_code(env: Env) -> None:
    pseudonym = add(env, ADA).json()["pseudonym"]
    assert withdraw(env, pseudonym).status_code == 404
    assert len(env.client.get("/cvs").json()) == 1


@pytest.mark.parametrize(
    "kind", ["text/plain", "application/x-www-form-urlencoded"]
)
def test_a_withdrawal_is_refused_unless_it_is_json(
    env: Env, kind: str
) -> None:
    posting_id = open_posting(env)
    code = apply_to(env, ADA, posting_id).json()["withdraw_code"]
    reply = env.client.post(
        "/applications/withdraw",
        content=f'{{"code": "{code}"}}',
        headers={"Content-Type": kind},
    )
    assert reply.status_code == 422
    assert len(env.client.get("/cvs").json()) == 1


def test_an_empty_or_long_code_is_refused(env: Env) -> None:
    assert withdraw(env, "").status_code == 422
    assert withdraw(env, "x" * 41).status_code == 422


def test_a_file_from_before_the_columns_is_brought_up(tmp_path: Path) -> None:
    """A repository file with the first form of the note table opens."""
    path = tmp_path / "work.db"
    key = "k" * 40
    first = Repository(path, key)
    first.connection.execute("DROP TABLE cv_origin")
    first.connection.execute(
        "CREATE TABLE cv_origin (pseudonym TEXT NOT NULL, source TEXT NOT "
        "NULL, posting_id TEXT NOT NULL DEFAULT '', added_at TEXT NOT NULL, "
        "PRIMARY KEY (pseudonym, source, posting_id))"
    )
    first.connection.execute(
        "INSERT INTO cv_origin VALUES ('C-1', 'recruiter', '', 'then')"
    )
    first.connection.commit()
    first.close()
    again = Repository(path, key)
    assert again.origins()["C-1"][0].consent == ""
    code = again.add_origin("C-2", "application", "P-1", "2-tr")
    assert again.withdrawal_of(code).pseudonym == "C-2"
    again.close()
