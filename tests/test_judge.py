"""The judge: reading scores, repeats, kappa, steps and the gate."""

import json

import httpx
import pytest

import config
from eval import judge
from src.guardrails.cloud_gate import CloudGate, CloudRefusedError

ITEM = {
    "id": "J001",
    "question": "Does the candidate know Python?",
    "reply": "yes",
    "statement": "Yes, the CV lists Python.",
    "evidence": "Skills: Python, SQL",
    "cv": "[NAME]\n\nSkills: Python, SQL\n",
    "scored": ["support", "faithfulness", "answer"],
}


def reply(support: int = 2, faith: int = 2, answer: int = 2) -> str:
    scores = {"support": support, "faithfulness": faith, "answer": answer}
    return json.dumps({"scores": scores, "reasons": {}})


class Script:
    """A client that gives the replies it was given, in turn."""

    def __init__(self, *replies: str) -> None:
        self.replies = list(replies)
        self.prompts: list[str] = []

    def __call__(self, prompt: str) -> str:
        self.prompts.append(prompt)
        return self.replies.pop(0)


@pytest.fixture(autouse=True)
def demo_mode(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DATA_MODE", "demo")
    monkeypatch.delenv("CITEHIRE_CLOUD_PAUSED", raising=False)


def test_scores_are_read_from_json() -> None:
    assert judge.parse_scores(reply(1, 0, 2), ITEM["scored"]) == {
        "support": 1,
        "faithfulness": 0,
        "answer": 2,
    }


def test_a_fenced_reply_is_read() -> None:
    text = "```json\n" + reply() + "\n```"
    assert judge.parse_scores(text, ["answer"]) == {"answer": 2}


@pytest.mark.parametrize("bad", ["no json", '{"scores": {"answer": 3}}', "{}"])
def test_a_bad_reply_is_refused(bad: str) -> None:
    with pytest.raises(judge.JudgeError):
        judge.parse_scores(bad, ["answer"])


def test_a_bool_is_not_a_score() -> None:
    with pytest.raises(judge.JudgeError):
        judge.parse_scores('{"scores": {"answer": true}}', ["answer"])


def test_each_item_is_judged_for_each_repeat() -> None:
    client = Script(reply(), reply(1), reply())
    verdict = judge.Judge(client, CloudGate()).judge(ITEM)
    assert len(client.prompts) == config.EVAL_JUDGE_REPEATS
    assert verdict.scores["support"] == 2
    assert verdict.agreement["support"] == pytest.approx(2 / 3)


def test_a_tie_takes_the_lower_score() -> None:
    assert judge.most_common([2, 1]) == 1


def test_the_prompt_holds_no_hint_of_the_flaw() -> None:
    text = judge.prompt_of(ITEM)
    assert "Skills: Python, SQL" in text and "support" in text
    assert "kind" not in ITEM and "design" not in text


def test_a_closed_gate_refuses_and_calls_nothing(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("CITEHIRE_CLOUD_PAUSED", "1")
    client = Script(reply())
    with pytest.raises(CloudRefusedError):
        judge.Judge(client, CloudGate()).judge(ITEM)
    assert client.prompts == []


def test_real_mode_refuses_the_judge(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DATA_MODE", "real")
    client = Script(reply())
    with pytest.raises(CloudRefusedError):
        judge.Judge(client, CloudGate()).judge(ITEM)
    assert client.prompts == []


def test_kappa_is_one_for_equal_lists() -> None:
    assert judge.cohen_kappa([0, 1, 2, 2], [0, 1, 2, 2]) == 1.0


def test_kappa_is_zero_for_chance_level() -> None:
    assert judge.cohen_kappa([0, 0, 1, 1], [0, 1, 0, 1]) == 0.0


def test_kappa_of_a_known_table() -> None:
    first = [2] * 20 + [1] * 5 + [2] * 5 + [1] * 20
    second = [2] * 20 + [2] * 5 + [1] * 5 + [1] * 20
    assert judge.cohen_kappa(first, second) == pytest.approx(0.6)


def test_kappa_when_both_never_vary() -> None:
    assert judge.cohen_kappa([2, 2], [2, 2]) == 1.0
    assert judge.cohen_kappa([2, 2], [1, 1]) == 0.0


def test_the_interval_holds_kappa() -> None:
    first = [0, 1, 2] * 10
    second = first[:25] + [2, 0, 1, 1, 0]
    low, high = judge.kappa_interval(first, second)
    assert low <= judge.cohen_kappa(first, second) <= high


def verdicts(scores: list[int]) -> list[judge.Verdict]:
    return [
        judge.Verdict(f"J{i}", {"answer": s}, {"answer": 1.0})
        for i, s in enumerate(scores)
    ]


def test_agreement_passes_at_the_minimum() -> None:
    labels = {f"J{i}": {"answer": s} for i, s in enumerate([0, 1, 2] * 4)}
    done = judge.agreement_of("m", verdicts([0, 1, 2] * 4), labels)
    assert done.passed() and done.items == {"answer": 12}


def test_a_judge_that_disagrees_fails() -> None:
    labels = {f"J{i}": {"answer": s} for i, s in enumerate([0, 1, 2] * 4)}
    done = judge.agreement_of("m", verdicts([2, 0, 1] * 4), labels)
    assert not done.passed()


LABELS = {f"J{i}": {"answer": s} for i, s in enumerate([0, 1, 2] * 4)}
GOOD, BAD = [0, 1, 2] * 4, [2, 0, 1] * 4


class Measure:
    """Measures a model by the scores it is given in a table."""

    def __init__(self, table: dict[str, list[int]]) -> None:
        self.table = table
        self.tried: list[str] = []

    def __call__(self, model: str) -> judge.Agreement:
        self.tried.append(model)
        return judge.agreement_of(model, verdicts(self.table[model]), LABELS)


def test_a_step_up_happens_only_after_a_failure() -> None:
    measure = Measure({"a": BAD, "b": GOOD, "c": GOOD})
    chosen, seen = judge.choose(("a", "b", "c"), measure)
    assert chosen and chosen.model == "b"
    assert measure.tried == ["a", "b"] and len(seen) == 2


def test_no_model_passing_gives_none() -> None:
    measure = Measure({"a": BAD, "b": BAD})
    chosen, seen = judge.choose(("a", "b"), measure)
    assert chosen is None and len(seen) == 2


def test_the_spend_stops_a_run() -> None:
    spend = judge.Spend(limit=10)
    spend.add(10)
    with pytest.raises(judge.BudgetError):
        spend.check()


class Server:
    """A fake provider that keeps what it was asked."""

    def __init__(self, status: int = 200) -> None:
        self.status = status
        self.request: httpx.Request | None = None

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.request = request
        if self.status != 200:
            return httpx.Response(self.status, json={})
        body = {
            "candidates": [{"content": {"parts": [{"text": reply()}]}}],
            "usageMetadata": {"totalTokenCount": 321},
        }
        return httpx.Response(200, json=body)


def gemini(server: Server) -> judge.GeminiClient:
    http = httpx.Client(transport=httpx.MockTransport(server))
    return judge.GeminiClient("m-1", "secret-key", http=http)


def test_the_client_sends_temperature_zero_and_counts() -> None:
    server = Server()
    client = gemini(server)
    assert client("hello") == reply()
    request = server.request
    assert request is not None
    body = json.loads(request.content)
    assert body["generationConfig"]["temperature"] == 0
    assert request.headers["x-goog-api-key"] == "secret-key"
    assert "secret-key" not in str(request.url)
    assert client.spend.tokens == 321


def test_an_error_does_not_show_the_key() -> None:
    client = gemini(Server(403))
    with pytest.raises(judge.JudgeError) as caught:
        client("hello")
    assert "secret-key" not in str(caught.value)


PAGES = {
    "": {"models": [{"name": "models/a"}], "nextPageToken": "t"},
    "t": {"models": [{"name": "models/b"}]},
}


def pages(request: httpx.Request) -> httpx.Response:
    return httpx.Response(200, json=PAGES[request.url.params["pageToken"]])


def test_the_model_list_follows_pages() -> None:
    http = httpx.Client(transport=httpx.MockTransport(pages))
    assert judge.list_models("k", http) == ["a", "b"]
