"""The names on the screen of the interviews, and the posting of an interview.

A candidate's name (only the name) is given for a sent invitation that was
not cancelled, to a person of the team list, and each showing is written
down with the invitation it rests on; the record audit checks that. An
invitation may name the posting it is for, and the interview gives its
job title.
"""

import json
from pathlib import Path

from eval import identity_cases
from src.approval import audit
from src.knowledge import job_posting
from tests.test_api_interviews import (
    cancel,
    decide,
    interviews,
    send,
    sent_interview,
)
from tests.test_api_m2 import AUTH, Env, invite


def names(env: Env, shown_to: str = "Deniz"):
    return env.client.get(
        "/approvals/interviews/names",
        params={"shown_to": shown_to},
        headers=AUTH,
    )


def add_posting(env: Env, title: str | None) -> str:
    """Keep a posting with a title and no requirements; return its id."""
    extraction = job_posting.Extraction(title, (), (), (), 0, 0, 0.0)
    return env.app.state.services.repository.add_posting("A job.", extraction)


def test_a_sent_interview_gives_the_name(tmp_path: Path) -> None:
    """The name of the candidate comes back with the interview's number.

    Only the name: no e-mail address, phone or link of the case is in the
    answer.
    """
    env = Env(tmp_path)
    with env.client:
        number, case = sent_interview(env)
        reply = names(env)
    env.close()
    assert reply.status_code == 200
    (shown,) = reply.json()
    assert shown["interview_id"] == number
    assert shown["name"] == case.name
    others = [case.email, *case.phones, case.link]
    assert not any(value and value in reply.text for value in others)


def test_no_name_before_the_invitation_is_sent(tmp_path: Path) -> None:
    """A request that waits or was approved and not sent gives no name."""
    env = Env(tmp_path)
    with env.client:
        case = identity_cases.make_case("classic", identity_cases.SEED)
        pseudonym = env.client.post("/cvs", json={"text": case.text}).json()[
            "pseudonym"
        ]
        number = invite(env, pseudonym).json()["id"]
        waiting = names(env).json()
        decide(env, number)
        approved = names(env).json()
    env.close()
    assert waiting == [] and approved == []


def test_no_name_after_a_cancel_is_sent(tmp_path: Path) -> None:
    """A cancelled interview is off the screen and gives no name."""
    env = Env(tmp_path)
    with env.client:
        number, _ = sent_interview(env)
        asked = cancel(env, number).json()["id"]
        decide(env, asked)
        send(env, asked)
        reply = names(env).json()
    env.close()
    assert reply == []


def test_names_only_for_a_person_of_the_team(tmp_path: Path) -> None:
    """A name off the team list is refused, and nothing is written."""
    env = Env(tmp_path)
    with env.client:
        sent_interview(env)
        stranger = names(env, "Mallory")
        empty = names(env, "")
        store = env.app.state.services.approvals.store
        written = store.showings()
    env.close()
    assert stranger.status_code == 422
    assert empty.status_code == 422
    assert written == []


def test_each_showing_is_written_down(tmp_path: Path) -> None:
    """A row per name shown: the person, the invitation, no identity value."""
    env = Env(tmp_path)
    with env.client:
        number, case = sent_interview(env)
        names(env, "Deniz")
        names(env, "Ayse")
        store = env.app.state.services.approvals.store
        rows = store.showings()
        report = audit.audit(store)
    env.close()
    assert [(row[2], row[3]) for row in rows] == [
        ("Deniz", number),
        ("Ayse", number),
    ]
    assert not identity_cases.remaining(json.dumps(rows), case)
    assert report.showings == 2 and report.violations == []


def test_the_audit_flags_a_name_shown_without_a_send(
    tmp_path: Path,
) -> None:
    """A showing written by hand for a request not sent is a violation."""
    env = Env(tmp_path)
    with env.client:
        case = identity_cases.make_case("classic", identity_cases.SEED)
        pseudonym = env.client.post("/cvs", json={"text": case.text}).json()[
            "pseudonym"
        ]
        number = invite(env, pseudonym).json()["id"]
        store = env.app.state.services.approvals.store
        store.show_names([(pseudonym, number)], "Deniz")
        report = audit.audit(store)
    env.close()
    (finding,) = report.violations
    assert finding.code == audit.SHOWN_WITHOUT_INVITATION
    assert finding.request_id == number
    assert report.unapproved == 1


def test_the_audit_flags_a_name_shown_after_a_cancel(
    tmp_path: Path,
) -> None:
    """A showing after the cancel went is a violation too."""
    env = Env(tmp_path)
    with env.client:
        number, _ = sent_interview(env)
        asked = cancel(env, number).json()["id"]
        decide(env, asked)
        send(env, asked)
        store = env.app.state.services.approvals.store
        pseudonym = interviews(env)[0]["pseudonym"]
        store.show_names([(pseudonym, number)], "Deniz")
        report = audit.audit(store)
    env.close()
    assert [f.code for f in report.violations] == [
        audit.SHOWN_WITHOUT_INVITATION
    ]


def test_an_interview_names_its_posting_title(tmp_path: Path) -> None:
    """The posting of the request is kept and its title comes back."""
    env = Env(tmp_path)
    with env.client:
        posting = add_posting(env, "Backend Developer")
        case = identity_cases.make_case("classic", identity_cases.SEED)
        pseudonym = env.client.post("/cvs", json={"text": case.text}).json()[
            "pseudonym"
        ]
        number = invite(env, pseudonym, posting_id=posting).json()["id"]
        decide(env, number)
        send(env, number)
        (found,) = interviews(env)
    env.close()
    assert found["posting_id"] == posting
    assert found["posting_title"] == "Backend Developer"


def test_an_unknown_posting_is_refused(tmp_path: Path) -> None:
    """An invitation for a posting that is not there is a 422."""
    env = Env(tmp_path)
    with env.client:
        pseudonym = env.client.post(
            "/cvs", json={"text": "Backend developer. Python."}
        ).json()["pseudonym"]
        reply = invite(env, pseudonym, posting_id="P-NOTTHERE")
    env.close()
    assert reply.status_code == 422


def test_an_interview_without_a_posting_has_no_title(
    tmp_path: Path,
) -> None:
    """An invitation made with no posting names none."""
    env = Env(tmp_path)
    with env.client:
        sent_interview(env)
        (found,) = interviews(env)
    env.close()
    assert found["posting_id"] is None and found["posting_title"] is None
