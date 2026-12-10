import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from eval import identity_cases
from src.agents import qa, session
from src.api.app import create_app
from src.api.repository import Repository, RepositoryError
from src.approval import audit
from src.approval.invitation import InvitationError
from src.approval.service import ApprovalService
from src.identity import intake
from tests.slots import workday
from tests.test_api import (
    GIVEN,
    KEY,
    LOOPBACK,
    POSTING,
    QuotingJudge,
    ScriptedJudge,
    fake_extraction,
)
from tests.test_approval_audit import carry_out_without_checks
from tests.test_invitation import Sink

TOKEN = "t" * 40
AUTH = {"Authorization": f"Bearer {TOKEN}"}
START = workday(5).isoformat()
CVS = [
    "Backend developer: Python and SQL and Terraform.",
    "Gardener with years of experience.",
    "Analyst: SQL and Python.",
]


class FakeAsker:
    """Answers every question with a fixed answer and keeps what it saw."""

    def __init__(self, answer: str = "yes", evidence: str = "") -> None:
        self.answer, self.evidence = answer, evidence
        self.seen: list[tuple] = []

    async def __call__(self, cvs, pseudonym, question) -> qa.Answer:
        self.seen.append((dict(cvs), pseudonym, question))
        if pseudonym not in cvs:
            raise qa.UnknownCandidateError(pseudonym)
        return qa.Answer(pseudonym, question, self.answer, self.evidence, None)


class FakeRanker:
    """Gives a fixed ranking run."""

    async def __call__(self, postings, cvs, posting_id) -> session.RankRun:
        order = tuple(reversed(list(cvs)))
        return session.RankRun(
            order, True, ("rank_candidates",), 2, 1.5, None, "rank", None
        )


class SetRanker:
    """Gives the order a test sets, as an agent's answer."""

    def __init__(self) -> None:
        self.order: tuple[str, ...] = ()

    async def __call__(self, postings, cvs, posting_id) -> session.RankRun:
        return session.RankRun(
            self.order, True, ("rank_candidates",), 2, 1.5, None, "rank", None
        )


class Env:
    """An API over a temporary store, with the stand-ins to look into."""

    def __init__(self, tmp_path: Path, **options) -> None:
        self.tmp_path = tmp_path
        self.store = intake.Store(tmp_path / "id.db", KEY)
        self.sink = options.pop("sink", Sink())
        self.judge = options.pop("judge", ScriptedJudge())
        self.asker = options.pop("asker", FakeAsker())
        self.repository = options.pop("repository", None)
        options.setdefault("token", TOKEN)
        self.app = create_app(
            self.store,
            extractor=fake_extraction,
            judge=self.judge,
            repository=self.repository,
            asker=self.asker,
            agent_ranker=options.pop("agent_ranker", FakeRanker()),
            deliver=self.sink,
            **options,
        )
        self.client = TestClient(self.app, base_url=LOOPBACK)

    def fill(self, texts=CVS) -> tuple[str, list[str]]:
        posting = self.client.post("/postings", json={"text": POSTING})
        pseudonyms = [
            self.client.post("/cvs", json={"text": t}, headers=GIVEN).json()[
                "pseudonym"
            ]
            for t in texts
        ]
        return posting.json()["posting_id"], pseudonyms

    def close(self) -> None:
        self.client.close()
        self.store.close()


@pytest.fixture
def env(tmp_path: Path):
    built = Env(tmp_path)
    with built.client:
        yield built
    built.store.close()


# --- Persistence ------------------------------------------------------


def test_postings_cvs_and_judgements_survive_a_restart(tmp_path: Path) -> None:
    path = tmp_path / "work.db"
    first = Env(tmp_path, repository=Repository(path, KEY))
    with first.client:
        posting_id, pseudonyms = first.fill()
        before = first.client.get(f"/postings/{posting_id}/ranking").json()
    assert first.judge.calls == 3
    first.repository.close()
    first.store.close()

    second = Env(tmp_path, repository=Repository(path, KEY))
    with second.client:
        assert [
            p["posting_id"] for p in second.client.get("/postings").json()
        ] == [posting_id]
        assert [c["pseudonym"] for c in second.client.get("/cvs").json()] == (
            pseudonyms
        )
        again = second.client.get(f"/postings/{posting_id}/ranking").json()
    assert again == before
    assert second.judge.calls == 0  # the judgements were kept, not asked
    second.repository.close()
    second.store.close()


def test_the_repository_file_is_encrypted_and_needs_the_key(
    tmp_path: Path,
) -> None:
    path = tmp_path / "work.db"
    kept = Repository(path, KEY)
    kept.add_cv("C-1", "a distinctive sentence about Kubernetes")
    kept.close()
    assert b"Kubernetes" not in path.read_bytes()
    with pytest.raises(RepositoryError):
        Repository(path, "wrong-passphrase-" + "q" * 20)
    reopened = Repository(path, KEY)
    assert reopened.get_cv("C-1") == "a distinctive sentence about Kubernetes"
    reopened.close()


def test_a_cv_that_changed_is_judged_again(tmp_path: Path) -> None:
    repo = Repository()
    from src.knowledge import requirement_match as rm

    result = rm.CvResult(
        (rm.Judgement("Python", "met", "Python"),), 1, 1, 1, 0.1
    )
    repo.save_judgement("P-1", "Python dev", result)
    assert repo.get_judgement("P-1", "Python dev") == result
    assert repo.get_judgement("P-1", "Python dev, 5 years") is None
    assert repo.get_judgement("P-2", "Python dev") is None


# --- Reading back ------------------------------------------------------


def test_list_and_detail_endpoints_read_back_kept_data(
    env: Env,
) -> None:
    posting_id, pseudonyms = env.fill()
    listing = env.client.get("/postings").json()
    assert listing == [
        {
            "posting_id": posting_id,
            "title": "Engineer",
            "requirements": 3,
            "approved": False,
        }
    ]
    detail = env.client.get(f"/postings/{posting_id}").json()
    assert detail["excluded"][0]["categories"] == ["gender"]
    cvs = env.client.get("/cvs").json()
    assert [c["pseudonym"] for c in cvs] == pseudonyms
    assert cvs[0]["characters"] == len(CVS[0])
    one = env.client.get(f"/cvs/{pseudonyms[0]}").json()
    assert one == {"pseudonym": pseudonyms[0], "content": CVS[0]}


def test_unknown_ids_are_404(env: Env) -> None:
    posting_id, _ = env.fill()
    assert env.client.get("/postings/P-NONE").status_code == 404
    assert env.client.get("/cvs/C-NONE").status_code == 404
    assert (
        env.client.get(
            f"/postings/{posting_id}/candidates/C-NONE/card"
        ).status_code
        == 404
    )
    assert (
        env.client.get("/postings/P-NONE/candidates/C-1/card").status_code
        == 404
    )


# --- The card ----------------------------------------------------------


def test_the_card_matches_the_ranking_and_quotes_every_claim(
    env: Env,
) -> None:
    posting_id, _ = env.fill()
    ranking = env.client.get(f"/postings/{posting_id}/ranking").json()
    cvs = env.client.get("/cvs").json()
    for entry in ranking["candidates"]:
        card = env.client.get(
            f"/postings/{posting_id}/candidates/{entry['pseudonym']}/card"
        ).json()
        assert (card["rank"], card["score"]) == (
            entry["rank"],
            round(entry["score"], 3),
        )
        assert card["pool_size"] == len(cvs) and card["title"] == "Engineer"
        assert card["coverage"] == round(entry["coverage"], 3)
        assert card["similarity"] == round(entry["similarity"], 3)
        content = env.client.get(f"/cvs/{entry['pseudonym']}").json()[
            "content"
        ]
        for item in card["items"]:
            if item["status"] != "unknown":
                assert item["quote"] in content
        assert sum(card["counts"].values()) == len(card["items"])
        assert card["duplicate_of"] == entry["duplicate_of"]


def test_the_card_names_the_cv_it_repeats(env: Env) -> None:
    """A CV uploaded again with a line added says which one it repeats."""
    cv = "Backend developer building REST APIs in Python and Docker daily"
    posting_id, (first, second) = env.fill([cv, "Curriculum vitae. " + cv])
    url = f"/postings/{posting_id}/candidates/{{}}/card"
    assert env.client.get(url.format(second)).json()["duplicate_of"] == first
    assert env.client.get(url.format(first)).json()["duplicate_of"] == ""


def test_a_repeat_takes_the_rank_of_its_first(env: Env) -> None:
    """The card counts people: a repeat shares its first's place."""
    cv = "Backend developer building REST APIs in Python and Docker daily"
    posting_id, (first, second) = env.fill([cv, "Curriculum vitae. " + cv])
    url = f"/postings/{posting_id}/candidates/{{}}/card"
    one, two = (env.client.get(url.format(p)).json() for p in (first, second))
    assert one["rank"] == two["rank"] == 1
    assert one["pool_size"] == two["pool_size"] == 1


def test_the_same_cvs_are_listed_both_ways(env: Env) -> None:
    """A CV and its near copy name each other; another CV names none."""
    cv = "Backend developer building REST APIs in Python and Docker daily"
    other = "Accountant keeping the books of a small firm for eight years"
    _, (first, second, third) = env.fill(
        [cv, "Curriculum vitae. " + cv, other]
    )
    same = {
        p: env.client.get(f"/cvs/{p}/same").json()["same_as"]
        for p in (first, second, third)
    }
    assert same == {first: [second], second: [first], third: []}
    assert env.client.get("/cvs/C-00000000/same").status_code == 404


def test_the_card_marks_a_line_left_out(env: Env) -> None:
    """A protected line is named by place and category, not judged."""
    line = "Marital status: married"
    cv = "Backend developer building REST APIs in Python\n" + line + "\n"
    posting_id, (pseudonym,) = env.fill([cv])
    card = env.client.get(
        f"/postings/{posting_id}/candidates/{pseudonym}/card"
    ).json()
    content = env.client.get(f"/cvs/{pseudonym}").json()["content"]
    assert card["left_out_categories"] == ["marital_status"]
    assert [content[a:b] for a, b in card["left_out"]] == [line]


# --- Questions and agent runs -----------------------------------------


def test_a_question_reaches_the_agent_with_the_pool(
    env: Env,
) -> None:
    env.asker.evidence = "Python"
    posting_id, pseudonyms = env.fill()
    reply = env.client.post(
        f"/postings/{posting_id}/candidates/{pseudonyms[0]}/questions",
        json={"question": "Does the candidate know Python?"},
    )
    assert reply.status_code == 200
    assert reply.json() == {
        "pseudonym": pseudonyms[0],
        "question": "Does the candidate know Python?",
        "answer": "yes",
        "evidence": "Python",
        "reason": None,
    }
    cvs, pseudonym, question = env.asker.seen[0]
    assert pseudonym == pseudonyms[0] and set(cvs) == set(pseudonyms)


@pytest.mark.parametrize(
    ("body", "code"),
    [({"question": ""}, 422), ({"question": "x" * 301}, 422), ({}, 422)],
)
def test_a_bad_question_is_refused(env: Env, body: dict, code: int) -> None:
    posting_id, pseudonyms = env.fill()
    url = f"/postings/{posting_id}/candidates/{pseudonyms[0]}/questions"
    assert env.client.post(url, json=body).status_code == code
    assert env.asker.seen == []


def test_a_question_about_an_unknown_candidate_or_posting_is_404(
    env: Env,
) -> None:
    posting_id, _ = env.fill()
    body = {"question": "Python?"}
    url = f"/postings/{posting_id}/candidates/C-NONE/questions"
    assert env.client.post(url, json=body).status_code == 404
    other = "/postings/P-NONE/candidates/C-1/questions"
    assert env.client.post(other, json=body).status_code == 404


def test_an_agent_run_reports_the_order_and_what_the_agent_did(
    env: Env,
) -> None:
    posting_id, pseudonyms = env.fill()
    run = env.client.post(f"/postings/{posting_id}/agent-runs").json()
    assert run["order"] == list(reversed(pseudonyms))
    assert run["tools"] == ["rank_candidates"] and run["strict"] is True
    assert run["failure"] is None and run["intent"] == "rank"
    assert env.client.post("/postings/P-NONE/agent-runs").status_code == 404


def test_an_agent_order_that_differs_from_the_code_is_shown(
    tmp_path: Path,
) -> None:
    ranker = SetRanker()
    env = Env(tmp_path, agent_ranker=ranker)
    posting_id, _ = env.fill()
    code = [
        c["pseudonym"]
        for c in env.client.get(f"/postings/{posting_id}/ranking").json()[
            "candidates"
        ]
    ]
    ranker.order = tuple(code)
    same = env.client.post(f"/postings/{posting_id}/agent-runs").json()
    ranker.order = tuple(reversed(code))
    other = env.client.post(f"/postings/{posting_id}/agent-runs").json()
    assert same["agrees"] is True and same["code_order"] == code
    assert other["agrees"] is False and other["code_order"] == code


# --- Approvals ---------------------------------------------------------


def canary_cv() -> str:
    """A CV text with an e-mail address, so an invitation can be sent."""
    return identity_cases.make_case("classic", identity_cases.SEED).text


def invite(env: Env, pseudonym: str, **overrides) -> dict:
    body = {
        "pseudonym": pseudonym,
        "reason": "first interview",
        "starts_at": START,
        "minutes": 45,
        "location": "Room 4",
        "language": "en",
        "requested_by": "recruiter",
        **overrides,
    }
    return env.client.post("/approvals", json=body, headers=AUTH)


def test_the_approval_flow_end_to_end_through_the_api(tmp_path: Path) -> None:
    env = Env(tmp_path)
    case = identity_cases.make_case("classic", identity_cases.SEED)
    with env.client:
        pseudonym = env.client.post("/cvs", json={"text": case.text}).json()[
            "pseudonym"
        ]
        asked = invite(env, pseudonym)
        assert asked.status_code == 200
        number = asked.json()["id"]
        assert asked.json()["status"] == "pending" and not asked.json()["sent"]
        listed = env.client.get("/approvals?status=pending", headers=AUTH)
        assert [r["id"] for r in listed.json()] == [number]
        # Nothing goes out before a decision.
        premature = env.client.post(f"/approvals/{number}/send", headers=AUTH)
        assert premature.status_code == 409 and env.sink.messages == []
        decided = env.client.post(
            f"/approvals/{number}/decision",
            json={"approve": True, "approver": "manager", "note": "ok"},
            headers=AUTH,
        )
        assert decided.json()["status"] == "approved"
        sent = env.client.post(f"/approvals/{number}/send", headers=AUTH)
        assert sent.status_code == 200 and sent.json()["sent"] is True
        again = env.client.post(f"/approvals/{number}/send", headers=AUTH)
        assert again.status_code == 409
        assert env.client.get(f"/approvals/{number}", headers=AUTH).json()[
            "sent"
        ]
    (message,) = env.sink.messages
    assert case.email in message["To"]
    report = audit.audit(env.store)
    assert report.findings == () and report.carried_out == 1
    env.close()


def test_the_preview_opens_no_identity(
    tmp_path: Path,
) -> None:
    env = Env(tmp_path)
    case = identity_cases.make_case("classic", identity_cases.SEED)
    with env.client:
        pseudonym = env.client.post("/cvs", json={"text": case.text}).json()[
            "pseudonym"
        ]
        number = invite(env, pseudonym, language="tr").json()["id"]
        shown = env.client.get(f"/approvals/{number}/preview", headers=AUTH)
        assert shown.status_code == 200
        preview = shown.json()
        assert preview["subject"] == "ilk görüşme daveti"
        assert preview["attachment"] == "invitation.ics"
        assert "[aday adı]" in preview["body"] and "Room 4" in preview["body"]
        # Looking opened nothing: no audit row, and the request is unused.
        assert env.store.audit_log() == []
        assert (
            env.client.get(f"/approvals/{number}", headers=AUTH).json()["sent"]
            is False
        )
        # What is sent reads the same, with the name in place of the mark.
        env.client.post(
            f"/approvals/{number}/decision",
            json={"approve": True, "approver": "manager"},
            headers=AUTH,
        )
        env.client.post(f"/approvals/{number}/send", headers=AUTH)
    (message,) = env.sink.messages
    first = case.name.split()[0]
    sent = message.get_body(("plain",)).get_content().strip()
    assert preview["body"].replace(" [aday adı]", f" {first}").strip() == sent
    env.close()


def test_the_preview_of_an_unknown_request_is_404(env: Env) -> None:
    assert (
        env.client.get("/approvals/99/preview", headers=AUTH).status_code
        == 404
    )


def test_a_request_tells_its_asked_decided_and_done_times(
    tmp_path: Path,
) -> None:
    env = Env(tmp_path)
    with env.client:
        _, pseudonyms = env.fill([canary_cv()])
        asked = invite(env, pseudonyms[0]).json()
        assert asked["requested_at"] and asked["decided_at"] is None
        assert asked["completed_at"] is None
        number = asked["id"]
        decided = env.client.post(
            f"/approvals/{number}/decision",
            json={"approve": True, "approver": "manager"},
            headers=AUTH,
        ).json()
        assert decided["decided_at"] and decided["completed_at"] is None
        sent = env.client.post(
            f"/approvals/{number}/send", headers=AUTH
        ).json()
        assert sent["completed_at"] and sent["sent"] is True
        assert (
            asked["requested_at"]
            <= decided["decided_at"]
            <= sent["completed_at"]
        )
    env.close()


def test_the_audit_endpoint_reports_the_records(tmp_path: Path) -> None:
    env = Env(tmp_path)
    with env.client:
        _, pseudonyms = env.fill([canary_cv()])
        empty = env.client.get("/approvals/audit", headers=AUTH).json()
        assert empty == {
            "requests": 0,
            "carried_out": 0,
            "openings": 0,
            "violations": 0,
            "warnings": 0,
            "unapproved": 0,
            "refused": 0,
            "erasures": 0,
            "showings": 0,
            "findings": [],
        }
        number = invite(env, pseudonyms[0]).json()["id"]
        env.client.post(
            f"/approvals/{number}/decision",
            json={"approve": True, "approver": "manager"},
            headers=AUTH,
        )
        env.client.post(f"/approvals/{number}/send", headers=AUTH)
        done = env.client.get("/approvals/audit", headers=AUTH).json()
        assert (done["requests"], done["carried_out"], done["openings"]) == (
            1,
            1,
            1,
        )
        assert done["violations"] == 0 and done["unapproved"] == 0
        # An opening by hand, with no approval behind it, is a violation.
        from src.identity.store import RevealGrant

        env.store.reveal(pseudonyms[0], RevealGrant("reviewer", "peek"))
        broken = env.client.get("/approvals/audit", headers=AUTH).json()
        assert broken["violations"] == 1 and broken["unapproved"] == 1
        # The finding itself, for the interface: a code and a pseudonym.
        assert broken["findings"] == [
            {
                "severity": "violation",
                "code": "opening-without-request",
                "request_id": None,
                "pseudonym": pseudonyms[0],
                "detail": f"opening of {pseudonyms[0]} names no request",
            }
        ]
    env.close()


def test_a_rejected_request_cannot_be_sent(env: Env) -> None:
    _, pseudonyms = env.fill()
    number = invite(env, pseudonyms[0]).json()["id"]
    env.client.post(
        f"/approvals/{number}/decision",
        json={"approve": False, "approver": "manager"},
        headers=AUTH,
    )
    sent = env.client.post(f"/approvals/{number}/send", headers=AUTH)
    assert sent.status_code == 409 and env.sink.messages == []
    twice = env.client.post(
        f"/approvals/{number}/decision",
        json={"approve": True, "approver": "manager"},
        headers=AUTH,
    )
    assert twice.status_code == 409


def test_no_address_is_a_422_and_nothing_is_sent(
    env: Env,
) -> None:
    _, pseudonyms = env.fill()  # plain texts: no address to send to
    number = invite(env, pseudonyms[0]).json()["id"]
    env.client.post(
        f"/approvals/{number}/decision",
        json={"approve": True, "approver": "manager"},
        headers=AUTH,
    )
    sent = env.client.post(f"/approvals/{number}/send", headers=AUTH)
    assert sent.status_code == 422 and "no usable e-mail" in sent.text
    assert env.sink.messages == []


def test_a_failed_send_is_a_502_and_can_be_tried_again(tmp_path: Path) -> None:
    sink = Sink(InvitationError("the e-mail could not be sent: down"))
    env = Env(tmp_path, sink=sink)
    with env.client:
        _, pseudonyms = env.fill([canary_cv()])
        number = invite(env, pseudonyms[0]).json()["id"]
        env.client.post(
            f"/approvals/{number}/decision",
            json={"approve": True, "approver": "manager"},
            headers=AUTH,
        )
        failed = env.client.post(f"/approvals/{number}/send", headers=AUTH)
        assert failed.status_code == 502 and "could not be sent" in failed.text
        sink.fail = None
        retried = env.client.post(f"/approvals/{number}/send", headers=AUTH)
        assert retried.status_code == 200 and len(sink.messages) == 1
    env.close()


@pytest.mark.parametrize(
    "overrides",
    [
        {"reason": "because"},
        {"minutes": 5},
        {"language": "de"},
        {"starts_at": "2020-01-01T10:00:00+00:00"},
        {"starts_at": "2040-01-01T10:00:00"},
        {"location": "write to someone@example.com"},
        {"pseudonym": "C-NONE"},
    ],
)
def test_a_bad_request_for_approval_is_refused(
    env: Env, overrides: dict
) -> None:
    _, pseudonyms = env.fill()
    body = {"pseudonym": pseudonyms[0], **overrides}
    reply = invite(env, body.pop("pseudonym"), **body)
    assert reply.status_code == 422
    assert env.client.get("/approvals", headers=AUTH).json() == []


def test_unknown_requests_are_404(env: Env) -> None:
    assert env.client.get("/approvals/99", headers=AUTH).status_code == 404
    decision = {"approve": True, "approver": "manager"}
    assert (
        env.client.post(
            "/approvals/99/decision", json=decision, headers=AUTH
        ).status_code
        == 404
    )
    assert (
        env.client.post("/approvals/99/send", headers=AUTH).status_code == 404
    )


# --- Who may call ------------------------------------------------------

APPROVAL_CALLS = [
    ("post", "/approvals"),
    ("get", "/approvals"),
    ("get", "/approvals/1"),
    ("post", "/approvals/1/decision"),
    ("post", "/approvals/1/send"),
    ("get", "/approvals/1/preview"),
    ("get", "/approvals/audit"),
    ("get", "/approvals/interviews"),
    ("post", "/approvals/interviews/1/reschedule"),
    ("post", "/approvals/interviews/1/cancel"),
]


@pytest.mark.parametrize(("method", "path"), APPROVAL_CALLS)
@pytest.mark.parametrize(
    "headers",
    [
        {},
        {"Authorization": "Bearer wrong"},
        {"Authorization": "Basic " + TOKEN},
        {"Authorization": TOKEN[:-1]},
    ],
)
def test_the_approval_endpoints_refuse_a_wrong_or_missing_token(
    env: Env, method: str, path: str, headers: dict
) -> None:
    reply = env.client.request(method.upper(), path, headers=headers, json={})
    assert reply.status_code == 401


@pytest.mark.parametrize(("method", "path"), APPROVAL_CALLS)
def test_the_approval_endpoints_are_off_without_a_token(
    tmp_path: Path, method: str, path: str
) -> None:
    env = Env(tmp_path, token=None)
    with env.client:
        reply = env.client.request(method.upper(), path, headers=AUTH, json={})
    env.store.close()
    assert reply.status_code == 503 and "without a token" in reply.text


def test_the_other_endpoints_do_not_need_the_token(env: Env) -> None:
    assert env.client.get("/postings").status_code == 200
    assert env.client.get("/cvs").status_code == 200


def test_a_foreign_host_name_is_refused(env: Env) -> None:
    reply = env.client.get("/postings", headers={"Host": "evil.example"})
    assert reply.status_code == 400


def test_the_interface_origin_may_confirm_requirements(
    env: Env,
) -> None:
    preflight = env.client.options(
        "/postings/P-1/requirements",
        headers={
            "Origin": "http://127.0.0.1:5173",
            "Access-Control-Request-Method": "PUT",
            "Access-Control-Request-Headers": "content-type",
        },
    )
    assert preflight.status_code == 200
    assert "PUT" in preflight.headers["access-control-allow-methods"]


def test_only_the_interfaces_own_origin_may_read_the_answers(env: Env) -> None:
    own = env.client.get(
        "/postings", headers={"Origin": "http://127.0.0.1:5173"}
    )
    assert (
        own.headers["access-control-allow-origin"] == "http://127.0.0.1:5173"
    )
    foreign = env.client.get(
        "/postings", headers={"Origin": "https://evil.example"}
    )
    assert "access-control-allow-origin" not in foreign.headers
    preflight = env.client.options(
        "/approvals/1/decision",
        headers={
            "Origin": "https://evil.example",
            "Access-Control-Request-Method": "POST",
        },
    )
    assert preflight.status_code == 400


# --- The approval path of the API, deliberately broken ----------------


def test_a_send_endpoint_that_skips_the_approval_is_caught(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(ApprovalService, "carry_out", carry_out_without_checks)
    env = Env(tmp_path)
    with env.client:
        _, pseudonyms = env.fill([canary_cv()])
        number = invite(env, pseudonyms[0]).json()["id"]
        # No decision was made, and the broken service sends anyway.
        env.client.post(f"/approvals/{number}/send", headers=AUTH)
    assert len(env.sink.messages) == 1
    from tests.test_approval_audit import unapproved_deliveries

    assert unapproved_deliveries(
        env.sink.messages, env.app.state.services.approvals
    ) == [(number, "no approved, completed request")]
    assert audit.OPENED_NOT_APPROVED in audit.audit(env.store).codes
    env.close()


# --- Leaks -------------------------------------------------------------


def scenario_bodies(
    tmp_path: Path, mail_expected: bool = True
) -> tuple[list, list[str]]:
    """Use every endpoint with canary CVs; return every response body."""
    cases = identity_cases.make_cases(4)
    env = Env(tmp_path, judge=QuotingJudge(), asker=FakeAsker("yes", "x"))
    bodies: list[str] = []
    with env.client:
        posting = env.client.post("/postings", json={"text": POSTING})
        posting_id = posting.json()["posting_id"]
        bodies += [posting.text, env.client.get("/postings").text]
        bodies.append(env.client.get(f"/postings/{posting_id}").text)
        pseudonyms = []
        for case in cases:
            made = env.client.post("/cvs", json={"text": case.text})
            pseudonyms.append(made.json()["pseudonym"])
            bodies.append(made.text)
        bodies += [env.client.get("/cvs").text]
        bodies += [env.client.get(f"/cvs/{p}").text for p in pseudonyms]
        bodies.append(
            env.client.put(
                f"/postings/{posting_id}/requirements",
                json={
                    "requirements": [
                        {"skill": "Python", "importance": "required"}
                    ]
                },
            ).text
        )
        bodies.append(env.client.get("/health").text)
        bodies.append(env.client.get(f"/postings/{posting_id}/ranking").text)
        bodies += [
            env.client.get(f"/postings/{posting_id}/candidates/{p}/card").text
            for p in pseudonyms
        ]
        bodies.append(
            env.client.post(
                f"/postings/{posting_id}/candidates/{pseudonyms[0]}/questions",
                json={"question": "Any skill?"},
            ).text
        )
        bodies.append(
            env.client.post(f"/postings/{posting_id}/agent-runs").text
        )
        asked = invite(env, pseudonyms[0])
        number = asked.json()["id"]
        bodies.append(asked.text)
        decided = env.client.post(
            f"/approvals/{number}/decision",
            json={"approve": True, "approver": "manager", "note": "ok"},
            headers=AUTH,
        )
        sent = env.client.post(f"/approvals/{number}/send", headers=AUTH)
        bodies += [
            env.client.get(f"/approvals/{number}/preview", headers=AUTH).text,
            env.client.get("/approvals/audit", headers=AUTH).text,
            decided.text,
            sent.text,
            env.client.get("/approvals", headers=AUTH).text,
            env.client.get(f"/approvals/{number}", headers=AUTH).text,
        ]
        # The invitation itself is the one place identity is allowed.
        assert len(env.sink.messages) == (1 if mail_expected else 0)
    env.close()
    return cases, bodies


def leaked(cases: list, bodies: list[str]) -> bool:
    return any(
        identity_cases.remaining(body, case)
        for body in bodies
        for case in cases
    )


def test_no_response_of_any_endpoint_holds_an_identity_value(
    tmp_path: Path,
) -> None:
    cases, bodies = scenario_bodies(tmp_path)
    assert len(bodies) > 20
    assert all(json.loads(b) is not None for b in bodies)
    assert not leaked(cases, bodies)


def test_the_leak_check_of_the_new_endpoints_catches_a_leak(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from tests.test_api import passthrough

    monkeypatch.setattr(intake, "separate", passthrough)
    # Nothing was separated, so there is no address to send an invitation to.
    cases, bodies = scenario_bodies(tmp_path, mail_expected=False)
    assert leaked(cases, bodies)


def test_the_default_app_opens_both_stores(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import config
    from src.api.app import create_default_app

    monkeypatch.setattr(config, "IDENTITY_DB_PATH", tmp_path / "id.db")
    monkeypatch.setattr(config, "WORK_DB_PATH", tmp_path / "work.db")
    monkeypatch.setenv(config.IDENTITY_KEY_VARIABLE, KEY)
    monkeypatch.setenv(config.API_TOKEN_VARIABLE, TOKEN)
    with TestClient(create_default_app(), base_url=LOOPBACK) as api:
        made = api.post("/cvs", json={"text": "Python developer, 5 years."})
        assert made.status_code == 200
        assert api.get("/approvals", headers=AUTH).status_code == 200
        assert api.get("/approvals").status_code == 401
    assert (tmp_path / "id.db").exists() and (tmp_path / "work.db").exists()
    assert b"Python developer" not in (tmp_path / "work.db").read_bytes()


def test_the_default_app_makes_a_token_of_its_own(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Without a token in the environment the real API keeps its own.

    The approvals are on (a wrong token is refused, not 503) and the token
    is in the data folder's file; the other routes need none.
    """
    import config
    from src.api.app import create_default_app

    monkeypatch.setattr(config, "IDENTITY_DB_PATH", tmp_path / "id.db")
    monkeypatch.setattr(config, "WORK_DB_PATH", tmp_path / "work.db")
    monkeypatch.setattr(config, "API_TOKEN_FILE", tmp_path / "api-token")
    monkeypatch.setenv(config.IDENTITY_KEY_VARIABLE, KEY)
    monkeypatch.delenv(config.API_TOKEN_VARIABLE, raising=False)
    with TestClient(create_default_app(), base_url=LOOPBACK) as api:
        assert api.get("/approvals", headers=AUTH).status_code == 401
        own = (tmp_path / "api-token").read_text().strip()
        mine = {"Authorization": f"Bearer {own}"}
        assert api.get("/approvals", headers=mine).status_code == 200
        assert api.get("/cvs").status_code == 200


def test_the_smoke_walk_needs_a_token_and_never_prints_it(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    from eval import smoke_api

    env_file = tmp_path / ".env"
    assert smoke_api.main(["--env", str(env_file)]) == 2
    env_file.write_text(f"API_TOKEN='{TOKEN}'\n")
    assert smoke_api.read_token(env_file) == TOKEN
    assert TOKEN not in capsys.readouterr().out


def erase(env: Env, pseudonym: str, **params) -> object:
    params.setdefault("erased_by", "recruiter")
    return env.client.delete(f"/cvs/{pseudonym}", params=params, headers=AUTH)


def test_a_candidate_can_be_erased(tmp_path: Path) -> None:
    env = Env(tmp_path)
    with env.client:
        posting_id, (pseudonym,) = env.fill([canary_cv()])
        env.client.get(f"/postings/{posting_id}/ranking")
        waiting = invite(env, pseudonym).json()
        gone = erase(env, pseudonym)
        assert gone.status_code == 200
        assert gone.json() == {
            "pseudonym": pseudonym,
            "cv_removed": True,
            "identity_removed": True,
            "requests_closed": 1,
        }
        assert env.client.get(f"/cvs/{pseudonym}").status_code == 404
        assert env.client.get("/cvs").json() == []
        closed = env.client.get(
            f"/approvals/{waiting['id']}", headers=AUTH
        ).json()
        assert closed["status"] == "rejected"
        assert invite(env, pseudonym).status_code == 422
        audited = env.client.get("/approvals/audit", headers=AUTH).json()
        assert audited["erasures"] == 1 and audited["violations"] == 0
    env.close()


def test_an_erased_cv_leaves_no_judgements(tmp_path: Path) -> None:
    env = Env(tmp_path)
    with env.client:
        posting_id, pseudonyms = env.fill()
        env.client.get(f"/postings/{posting_id}/ranking")
        erase(env, pseudonyms[0])
        after = env.client.get(f"/postings/{posting_id}/ranking").json()
        assert pseudonyms[0] not in [
            c["pseudonym"] for c in after["candidates"]
        ]
    env.close()


def test_erasing_the_cv_alone_keeps_the_identity(tmp_path: Path) -> None:
    env = Env(tmp_path)
    with env.client:
        _, (pseudonym,) = env.fill([canary_cv()])
        gone = erase(env, pseudonym, identity="false").json()
        assert gone["cv_removed"] and not gone["identity_removed"]
        assert env.client.get(f"/cvs/{pseudonym}").status_code == 404
        assert invite(env, pseudonym).status_code == 200
    env.close()


def test_erasing_an_unknown_candidate_is_a_404(tmp_path: Path) -> None:
    env = Env(tmp_path)
    with env.client:
        assert erase(env, "C-00000000").status_code == 404
    env.close()


def test_erasing_needs_the_token(tmp_path: Path) -> None:
    env = Env(tmp_path)
    with env.client:
        _, (pseudonym,) = env.fill([canary_cv()])
        bare = env.client.delete(
            f"/cvs/{pseudonym}", params={"erased_by": "recruiter"}
        )
        assert bare.status_code == 401
        assert env.client.get(f"/cvs/{pseudonym}").status_code == 200
    env.close()


def test_a_refused_step_shows_in_the_audit_counts(tmp_path: Path) -> None:
    env = Env(tmp_path)
    with env.client:
        _, (pseudonym,) = env.fill([canary_cv()])
        made = invite(env, pseudonym).json()
        decision = {"approver": "manager", "approve": False}
        path = f"/approvals/{made['id']}/decision"
        env.client.post(path, json=decision, headers=AUTH)
        refused = env.client.post(path, json=decision, headers=AUTH)
        assert refused.status_code == 409
        audited = env.client.get("/approvals/audit", headers=AUTH).json()
        assert audited["refused"] == 1
    env.close()
