"""The evaluation record of a candidate; no model runs.

It checks what the record says about the people who decided and that it
carries no identity value and no free text. It does not check the document
the interface makes from it (`web/src/lib/candidateReport.test.ts`).
"""

from pathlib import Path

import pytest

from src.knowledge import judgement_stamp
from tests.test_api_m2 import AUTH, Env, invite
from tests.test_years_check import REACHABLE, WarnedJudge, check, filled


@pytest.fixture
def env(tmp_path: Path):
    built = Env(tmp_path, judge=WarnedJudge())
    with built.client:
        yield built
    built.store.close()


def record(env: Env, posting_id: str, pseudonym: str, headers=AUTH):
    return env.client.get(
        f"/postings/{posting_id}/candidates/{pseudonym}/record",
        headers=headers,
    )


def test_it_needs_the_token(env: Env) -> None:
    posting_id, pseudonym = filled(env)
    assert record(env, posting_id, pseudonym, headers={}).status_code == 401


def test_it_names_the_judge(env: Env) -> None:
    posting_id, pseudonym = filled(env)
    got = record(env, posting_id, pseudonym).json()
    assert got["judge"] == judgement_stamp.stamp()
    assert got["checks"] == [] and got["requests"] == []


def test_every_answer_about_years_is_kept(env: Env) -> None:
    posting_id, pseudonym = filled(env)
    check(env, posting_id, pseudonym, choice="partial")
    check(env, posting_id, pseudonym, choice="met")
    got = record(env, posting_id, pseudonym).json()["checks"]
    assert [c["choice"] for c in got] == ["partial", "met"]
    assert {c["decided_by"] for c in got} == {"recruiter"}
    assert all(c["decided_at"] for c in got)


def test_no_identity_value_or_free_text_is_in_it(env: Env) -> None:
    posting_id, pseudonym = filled(env, REACHABLE)
    check(env, posting_id, pseudonym)
    assert invite(env, pseudonym).is_success
    reply = record(env, posting_id, pseudonym)
    assert reply.json()["requests"][0]["status"] == "pending"
    assert "qorvin" not in reply.text.casefold()
    for field in ("reason", "note", "location"):
        assert field not in reply.json()["requests"][0]


def test_an_unknown_candidate_is_not_found(env: Env) -> None:
    posting_id, _ = filled(env)
    assert record(env, posting_id, "C-00000000").status_code == 404
