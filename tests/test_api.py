import threading
import urllib.request
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

import config
from eval import golden, identity_cases, metrics, run_eval
from src.api import schemas
from src.api.app import create_app
from src.identity import detect, intake
from src.knowledge import job_posting, ollama, requirement_match
from src.knowledge.job_posting import Requirement

KEY = "api-test-passphrase-" + "k" * 20
LOOPBACK = "http://127.0.0.1"
POSTING = (
    "Required: Python and SQL. Preferred: Terraform. Male candidates only."
)

PYTHON = Requirement(skill="Python", importance="required", quote="Python")
SQL = Requirement(skill="SQL", importance="required", quote="SQL")
TERRAFORM = Requirement(
    skill="Terraform", importance="preferred", quote="Terraform"
)
MALE = Requirement(
    skill="male candidates",
    importance="preferred",
    quote="Male candidates only.",
)


def fake_extraction(*args: object, **kwargs: object) -> job_posting.Extraction:
    return job_posting.Extraction(
        "Engineer",
        (PYTHON, SQL, TERRAFORM),
        (job_posting.Excluded(MALE, ("gender",)),),
        (job_posting.Dropped("Rust", "quote is not in the posting"),),
        300,
        100,
        1.0,
    )


class ScriptedJudge:
    """A stand-in judge: the statuses depend on words of the CV."""

    def __init__(self) -> None:
        self.calls = 0

    def __call__(self, requirements: list[Requirement], cv: str):
        self.calls += 1
        judgements = []
        for requirement in requirements:
            found = requirement.skill.casefold() in cv.casefold()
            judgements.append(
                requirement_match.Judgement(
                    requirement.skill,
                    "met" if found else "unknown",
                    requirement.skill if found else "",
                )
            )
        return requirement_match.CvResult(tuple(judgements), 1, 10, 5, 0.1)


@pytest.fixture
def judge() -> ScriptedJudge:
    return ScriptedJudge()


@pytest.fixture
def client(tmp_path: Path, judge: ScriptedJudge):
    store = intake.Store(tmp_path / "id.db", KEY)
    app = create_app(store, extractor=fake_extraction, judge=judge)
    with TestClient(app, base_url=LOOPBACK) as test_client:
        test_client.store = store  # type: ignore[attr-defined]
        yield test_client
    store.close()


def test_a_posting_returns_requirements_exclusions_and_drops(client) -> None:
    reply = client.post("/postings", json={"text": POSTING})
    assert reply.status_code == 200
    body = reply.json()
    assert body["posting_id"].startswith("P-")
    assert [r["skill"] for r in body["requirements"]] == [
        "Python",
        "SQL",
        "Terraform",
    ]
    assert body["excluded"][0]["categories"] == ["gender"]
    assert body["dropped"][0]["reason"] == "quote is not in the posting"


def test_a_cv_upload_returns_only_a_pseudonym(client) -> None:
    case = identity_cases.make_case("classic", identity_cases.SEED)
    reply = client.post("/cvs", json={"text": case.text})
    assert reply.status_code == 200
    assert set(reply.json()) == {
        "pseudonym",
        "status",
        "identity",
        "pages",
        "partly_read",
        "dates_apart",
    }
    assert reply.json()["status"] == "added"
    assert reply.json()["pseudonym"].startswith("C-")
    assert identity_cases.remaining(reply.text, case) == []
    assert client.store.count() == 1


# A one-line test CV names nobody, and a CV like that is kept from the model
# until someone gives the identity: the tests that rank such lines give one.
# The name stands in no test text, so the content is what was sent.
GIVEN = {"X-Candidate-Name": "Qorvin Zayde"}


def cv_text(name: str, email: str, skills: str) -> str:
    return f"{name}\n{email}\n\n{skills}"


def test_the_length_is_measured_after_the_identity_is_cut(client) -> None:
    """Link lines shrink to a placeholder, so they must not count."""
    links = "\n".join(
        f"https://www.linkedin.com/in/{'a' * 180}{n}" for n in range(24)
    )
    body = "Python developer. " * 440
    text = cv_text("Ayse Ornek", "ayse@example.com", f"{links}\n\n{body}")
    assert requirement_match.too_long(text) != ""
    assert client.post("/cvs", json={"text": text}).status_code == 200


def test_the_same_person_is_not_added_twice(client) -> None:
    text = cv_text("Ayse Ornek", "ayse@example.com", "Python developer.")
    first = client.post("/cvs", json={"text": text}).json()
    again = client.post("/cvs", json={"text": text}).json()
    assert first["status"] == "added"
    assert again == {
        "pseudonym": first["pseudonym"],
        "status": "unchanged",
        "identity": "guessed",
        "pages": 0,
        "partly_read": False,
        "dates_apart": False,
    }
    assert len(client.get("/cvs").json()) == 1
    assert client.store.count() == 1


def test_a_changed_cv_of_the_same_person_replaces_the_text(client) -> None:
    first = client.post(
        "/cvs",
        json={
            "text": cv_text("Ayse Ornek", "ayse@example.com", "Python only.")
        },
    ).json()
    changed = client.post(
        "/cvs",
        json={
            "text": cv_text(
                "Ayse Ornek", "AYSE@example.com", "Python and SQL."
            )
        },
    ).json()
    # The e-mail differs only in case; the person is the same.
    assert changed == {
        "pseudonym": first["pseudonym"],
        "status": "updated",
        "identity": "guessed",
        "pages": 0,
        "partly_read": False,
        "dates_apart": False,
    }
    kept = client.get(f"/cvs/{first['pseudonym']}").json()["content"]
    assert "SQL" in kept
    assert len(client.get("/cvs").json()) == 1


def test_two_people_are_never_merged_by_name_alone(client) -> None:
    one = client.post(
        "/cvs",
        json={"text": cv_text("Ali Yilmaz", "ali.a@example.com", "Cook.")},
    ).json()
    two = client.post(
        "/cvs",
        json={"text": cv_text("Ali Yilmaz", "ali.b@example.com", "Cook.")},
    ).json()
    assert two["status"] == "added"
    assert one["pseudonym"] != two["pseudonym"]
    assert len(client.get("/cvs").json()) == 2


def test_a_cv_without_contact_values_is_always_a_new_person(client) -> None:
    text = "A developer who writes Python."
    first = client.post("/cvs", json={"text": text}).json()
    second = client.post("/cvs", json={"text": text}).json()
    assert second["status"] == "added"
    assert first["pseudonym"] != second["pseudonym"]


def test_the_ranking_is_sorted_and_carries_the_quotes(client) -> None:
    posting = client.post("/postings", json={"text": POSTING}).json()
    for text in (
        "Backend developer: Python and SQL and Terraform.",
        "Gardener with years of experience.",
        "Analyst: SQL and Python.",
    ):
        client.post("/cvs", json={"text": text}, headers=GIVEN)
    reply = client.get(f"/postings/{posting['posting_id']}/ranking")
    assert reply.status_code == 200
    candidates = reply.json()["candidates"]
    assert [c["rank"] for c in candidates] == [1, 2, 3]
    scores = [c["score"] for c in candidates]
    assert scores == sorted(scores, reverse=True)
    best = candidates[0]
    assert {j["skill"]: j["status"] for j in best["judgements"]} == {
        "Python": "met",
        "SQL": "met",
        "Terraform": "met",
    }
    assert best["judgements"][0]["quote"] == "Python"
    assert best["judgements"][0]["importance"] == "required"
    assert candidates[-1]["coverage"] == 0.0


def test_a_second_ranking_does_not_ask_the_model_again(
    client, judge: ScriptedJudge
) -> None:
    posting = client.post("/postings", json={"text": POSTING}).json()
    client.post("/cvs", json={"text": "Python developer."}, headers=GIVEN)
    client.post("/cvs", json={"text": "SQL analyst."}, headers=GIVEN)
    url = f"/postings/{posting['posting_id']}/ranking"
    first = client.get(url).json()
    calls = judge.calls
    assert calls == 2
    assert client.get(url).json() == first
    assert judge.calls == calls


def test_a_ranking_without_cvs_is_an_empty_list(client) -> None:
    posting = client.post("/postings", json={"text": POSTING}).json()
    reply = client.get(f"/postings/{posting['posting_id']}/ranking")
    assert reply.json()["candidates"] == []


def test_progress_counts_the_judged_cvs_without_asking_the_model(
    client, judge: ScriptedJudge
) -> None:
    posting = client.post("/postings", json={"text": POSTING}).json()
    url = f"/postings/{posting['posting_id']}/progress"
    assert client.get(url).json() == {
        "posting_id": posting["posting_id"],
        "done": 0,
        "total": 0,
        "best": [],
    }
    client.post("/cvs", json={"text": "Python developer."}, headers=GIVEN)
    client.post("/cvs", json={"text": "SQL analyst."}, headers=GIVEN)
    assert client.get(url).json()["done"] == 0
    assert client.get(url).json()["total"] == 2
    client.get(f"/postings/{posting['posting_id']}/ranking")
    calls = judge.calls
    assert client.get(url).json()["done"] == 2
    assert judge.calls == calls


class PausingJudge(ScriptedJudge):
    """Judges the first CV, then waits until the test lets it go on."""

    def __init__(self) -> None:
        super().__init__()
        self.first_done = threading.Event()
        self.go_on = threading.Event()

    def __call__(self, requirements: list[Requirement], cv: str):
        if self.calls == 1:
            self.first_done.set()
            assert self.go_on.wait(timeout=20)
        return super().__call__(requirements, cv)


def test_progress_is_readable_while_the_ranking_is_running(
    tmp_path: Path,
) -> None:
    judge = PausingJudge()
    store = intake.Store(tmp_path / "id.db", KEY)
    app = create_app(store, extractor=fake_extraction, judge=judge)
    with TestClient(app, base_url=LOOPBACK) as client:
        posting = client.post("/postings", json={"text": POSTING}).json()
        for text in ("Python developer.", "SQL analyst.", "Gardener."):
            client.post("/cvs", json={"text": text}, headers=GIVEN)
        posting_id = posting["posting_id"]
        outcome: list = []
        ranking = threading.Thread(
            target=lambda: outcome.append(
                client.get(f"/postings/{posting_id}/ranking").json()
            )
        )
        ranking.start()
        assert judge.first_done.wait(timeout=20)
        midway = client.get(f"/postings/{posting_id}/progress").json()
        judge.go_on.set()
        ranking.join(timeout=20)
        done = client.get(f"/postings/{posting_id}/progress").json()
    store.close()
    final = outcome[0]["candidates"]
    assert (midway["done"], midway["total"]) == (1, 3)
    assert (done["done"], done["total"]) == (3, 3)
    # Midway only the one judged CV can be among the best; at the end the
    # best are the top of the real ranking, with the same scores.
    assert len(midway["best"]) == 1
    assert midway["best"][0]["pseudonym"] in [c["pseudonym"] for c in final]
    assert [b["pseudonym"] for b in done["best"]] == [
        c["pseudonym"] for c in final
    ]
    assert [b["score"] for b in done["best"]] == [c["score"] for c in final]
    assert set(done["best"][0]) == {"pseudonym", "score", "met", "total"}


def test_progress_of_an_unknown_posting_is_a_404(client) -> None:
    assert client.get("/postings/P-NOPE/progress").status_code == 404


def test_an_unknown_posting_is_a_404(client) -> None:
    assert client.get("/postings/P-NOPE/ranking").status_code == 404


@pytest.mark.parametrize(
    "payload",
    [{"text": ""}, {}, {"text": "x" * (schemas.MAX_TEXT_CHARS + 1)}],
)
def test_bad_bodies_are_refused(client, payload: dict) -> None:
    assert client.post("/postings", json=payload).status_code == 422
    assert client.post("/cvs", json=payload).status_code == 422


class RaisingExtractor:
    """A stand-in extractor that always raises the given error."""

    def __init__(self, error: Exception) -> None:
        self.error = error

    def __call__(self, *args: object, **kwargs: object):
        raise self.error


@pytest.mark.parametrize(
    ("error", "code"),
    [
        (ollama.PromptTooLongError("too long"), 413),
        (ollama.TruncatedPromptError("cut"), 502),
        (ollama.OllamaError("down"), 503),
        (job_posting.ExtractionError("bad json"), 502),
    ],
)
def test_model_problems_become_clear_http_errors(
    tmp_path: Path, error: Exception, code: int
) -> None:
    store = intake.Store(tmp_path / "id.db", KEY)
    app = create_app(store, extractor=RaisingExtractor(error))
    with TestClient(app, base_url=LOOPBACK) as test_client:
        reply = test_client.post("/postings", json={"text": POSTING})
    store.close()
    assert reply.status_code == code
    assert reply.json()["detail"]


class QuotingJudge:
    """A stand-in judge that quotes the first words of every CV.

    Quotes are how CV content reaches a response, so this is the way a
    leak in the content would show up in the ranking.
    """

    def __call__(self, requirements: list[Requirement], cv: str):
        quote = cv[:160]
        judgements = tuple(
            requirement_match.Judgement(r.skill, "met", quote)
            for r in requirements
        )
        return requirement_match.CvResult(judgements, 1, 10, 5, 0.1)


def run_canary_cvs(tmp_path: Path) -> tuple[list, list[str]]:
    """Upload canary CVs through the API; collect every response body."""
    cases = identity_cases.make_cases(5)
    store = intake.Store(tmp_path / "id.db", KEY)
    app = create_app(store, extractor=fake_extraction, judge=QuotingJudge())
    bodies = []
    with TestClient(app, base_url=LOOPBACK) as api:
        posting = api.post("/postings", json={"text": POSTING})
        bodies.append(posting.text)
        for case in cases:
            bodies.append(api.post("/cvs", json={"text": case.text}).text)
        url = f"/postings/{posting.json()['posting_id']}/ranking"
        ranking = api.get(url)
        assert ranking.status_code == 200
        bodies.append(ranking.text)
    store.close()
    return cases, bodies


def leaked(cases: list, bodies: list[str]) -> bool:
    return any(
        identity_cases.remaining(body, case)
        for body in bodies
        for case in cases
    )


def test_no_response_holds_an_identity_value(tmp_path: Path) -> None:
    cases, bodies = run_canary_cvs(tmp_path)
    assert len(bodies) == len(cases) + 2
    assert not leaked(cases, bodies)


def test_the_check_catches_a_leak_through_the_api(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # A deliberate leak: separation that removes nothing. The judge quotes
    # the CV, so the ranking response now carries the identity.
    monkeypatch.setattr(intake, "separate", passthrough)
    cases, bodies = run_canary_cvs(tmp_path)
    assert leaked(cases, bodies)


def passthrough(text: str, known=None) -> detect.Separated:
    """A separation that removes nothing: the deliberate leak."""
    # A broken separation believes it worked.
    return detect.Separated(
        text, detect.IdentityRecord(), status=detect.GUESSED
    )


def server_is_up() -> bool:
    try:
        urllib.request.urlopen(config.OLLAMA_URL + "/api/version", timeout=2)
    except OSError:
        return False
    return True


@pytest.mark.skipif(not server_is_up(), reason="needs the model server")
def test_the_real_model_ranks_a_golden_dev_pool(tmp_path: Path) -> None:
    example = run_eval.ranking_examples(golden.load(), "dev")[0]
    store = intake.Store(tmp_path / "id.db", KEY)
    with TestClient(create_app(store), base_url=LOOPBACK) as real:
        posting = real.post("/postings", json={"text": example.posting_text})
        assert posting.status_code == 200
        grade = {}
        for candidate in example.candidates:
            reply = real.post(
                "/cvs", json={"text": candidate.cv_text}, headers=GIVEN
            )
            grade[reply.json()["pseudonym"]] = candidate.relevance
        url = f"/postings/{posting.json()['posting_id']}/ranking"
        listed = real.get(url).json()["candidates"]
    store.close()
    order = [grade[c["pseudonym"]] for c in listed]
    assert len(order) == len(example.candidates)
    assert metrics.ndcg_at_k(order, 5) >= 0.8


def test_the_text_route_is_off_unless_asked(monkeypatch, tmp_path) -> None:
    """Without the variable the application has no `POST /cvs`."""
    monkeypatch.delenv(config.TEXT_CVS_VARIABLE)
    store = intake.Store(tmp_path / "id.db", KEY)
    app = create_app(store, extractor=fake_extraction)
    with TestClient(app, base_url=LOOPBACK) as off:
        reply = off.post("/cvs", json={"text": "Python developer."})
    store.close()
    assert reply.status_code in (404, 405)
