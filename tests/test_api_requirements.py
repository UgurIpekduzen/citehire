from pathlib import Path

import pytest

from src.api.repository import Repository
from src.knowledge import requirement_match
from tests.test_api import POSTING
from tests.test_api_m2 import CVS, KEY, Env

NEW = [
    {"skill": "Python", "importance": "required", "min_years": 3},
    {"skill": "Kubernetes", "importance": "preferred"},
]


def url(posting_id: str) -> str:
    return f"/postings/{posting_id}/requirements"


@pytest.fixture
def env(tmp_path: Path):
    built = Env(tmp_path)
    with built.client:
        yield built
    built.store.close()


def test_a_posting_starts_unapproved_with_default_weights(
    env: Env,
) -> None:
    posting_id, _ = env.fill()
    got = env.client.get(f"/postings/{posting_id}").json()
    assert got["approved"] is False
    assert got["weights"] == {
        "required": 2.0,
        "preferred": 1.0,
        "similarity": 0.0,
    }
    assert got["text"] == POSTING


def test_a_confirmed_list_replaces_the_extracted_one(env: Env) -> None:
    posting_id, _ = env.fill()
    reply = env.client.put(url(posting_id), json={"requirements": NEW})
    assert reply.status_code == 200
    body = reply.json()
    assert body["approved"] is True
    assert [
        (r["skill"], r["importance"], r["min_years"])
        for r in body["requirements"]
    ] == [
        ("Python", "required", 3),
        ("Kubernetes", "preferred", None),
    ]
    # What a person adds is its own quote; the exclusion stays shown.
    assert body["requirements"][1]["quote"] == "Kubernetes"
    assert body["excluded"][0]["categories"] == ["gender"]
    again = env.client.get(f"/postings/{posting_id}").json()
    assert again["requirements"] == body["requirements"]
    summary = env.client.get("/postings").json()
    assert summary[0]["approved"] is True and summary[0]["requirements"] == 2


def test_the_ranking_uses_the_confirmed_list(env: Env) -> None:
    posting_id, _ = env.fill()
    before = env.client.get(f"/postings/{posting_id}/ranking").json()
    assert len(before["candidates"][0]["judgements"]) == 3
    calls = env.judge.calls
    env.client.put(url(posting_id), json={"requirements": NEW})
    after = env.client.get(f"/postings/{posting_id}/ranking").json()
    skills = [j["skill"] for j in after["candidates"][0]["judgements"]]
    assert skills == ["Python", "Kubernetes"]
    # The old judgements were made against the old list: asked again.
    assert env.judge.calls == calls + len(CVS)


def test_a_protected_requirement_is_refused_in_code(env: Env) -> None:
    posting_id, _ = env.fill()
    for skill in ("male candidates only", "Under 30 years old"):
        reply = env.client.put(
            url(posting_id),
            json={
                "requirements": [{"skill": skill, "importance": "required"}]
            },
        )
        assert reply.status_code == 422
        assert "protected attribute" in reply.text
    # Nothing was kept.
    assert (
        env.client.get(f"/postings/{posting_id}").json()["approved"] is False
    )


@pytest.mark.parametrize(
    "requirements",
    [
        [],
        [{"skill": "", "importance": "required"}],
        [{"skill": "   ", "importance": "required"}],
        [{"skill": "Python", "importance": "nice"}],
        [{"skill": "Python", "importance": "required", "min_years": -1}],
        [
            {"skill": "Python", "importance": "required"},
            {"skill": "python", "importance": "preferred"},
        ],
    ],
)
def test_a_bad_list_is_refused_and_changes_nothing(
    env: Env, requirements: list
) -> None:
    posting_id, _ = env.fill()
    reply = env.client.put(
        url(posting_id), json={"requirements": requirements}
    )
    assert reply.status_code == 422
    detail = env.client.get(f"/postings/{posting_id}").json()
    assert detail["approved"] is False and len(detail["requirements"]) == 3


def test_an_unknown_posting_is_404(env: Env) -> None:
    reply = env.client.put(url("P-NONE"), json={"requirements": NEW})
    assert reply.status_code == 404


def test_the_confirmation_survives_a_restart(tmp_path: Path) -> None:
    path = tmp_path / "work.db"
    first = Env(tmp_path, repository=Repository(path, KEY))
    with first.client:
        posting_id, _ = first.fill()
        first.client.put(url(posting_id), json={"requirements": NEW})
    first.repository.close()
    first.store.close()
    second = Env(tmp_path, repository=Repository(path, KEY))
    with second.client:
        got = second.client.get(f"/postings/{posting_id}").json()
    assert got["approved"] is True and len(got["requirements"]) == 2
    second.repository.close()
    second.store.close()


def test_a_file_without_the_approval_column_is_upgraded(
    tmp_path: Path,
) -> None:
    import sqlcipher3

    path = tmp_path / "old.db"
    old = sqlcipher3.connect(str(path))
    old.execute(f"PRAGMA key = '{KEY}'")
    old.execute(
        "CREATE TABLE posting "
        "(id TEXT PRIMARY KEY, text TEXT, extraction TEXT)"
    )
    old.execute("INSERT INTO posting VALUES ('P-OLD', 'text', '{}')")
    old.commit()
    old.close()
    upgraded = Repository(path, KEY)
    row = upgraded.connection.execute(
        "SELECT approved FROM posting WHERE id = 'P-OLD'"
    ).fetchone()
    assert row == (0,)
    upgraded.close()


def test_a_cv_judged_before_the_change_is_not_reused(tmp_path: Path) -> None:
    repo = Repository()
    from src.api.repository import StoredPosting
    from tests.test_api import fake_extraction

    posting_id = repo.add_posting("text", fake_extraction())
    result = requirement_match.CvResult(
        (requirement_match.Judgement("Python", "met", "Python"),), 1, 1, 1, 0.1
    )
    repo.save_judgement(posting_id, "cv", result)
    kept = repo.replace_requirements(posting_id, [])
    assert isinstance(kept, StoredPosting) and kept.approved
    assert repo.get_judgement(posting_id, "cv") is None
    assert repo.replace_requirements("P-NONE", []) is None


def test_a_list_holds_at_most_a_hundred(env: Env) -> None:
    """A long posting's list can be approved, up to 100 items."""
    posting_id, _ = env.fill()
    many = [
        {"skill": f"Skill {n}", "importance": "required"} for n in range(101)
    ]
    full = env.client.put(url(posting_id), json={"requirements": many[:100]})
    assert full.status_code == 200
    over = env.client.put(url(posting_id), json={"requirements": many})
    assert over.status_code == 422


def test_a_confirmed_list_keeps_its_groups(env: Env) -> None:
    """The screen sends the group back, and it is kept with the posting."""
    posting_id, _ = env.fill()
    items = [item | {"group": "alt-1"} for item in NEW]
    reply = env.client.put(url(posting_id), json={"requirements": items})
    assert [r["group"] for r in reply.json()["requirements"]] == ["alt-1"] * 2
    again = env.client.get(f"/postings/{posting_id}").json()
    assert [r["group"] for r in again["requirements"]] == ["alt-1"] * 2
