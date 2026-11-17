"""The judge: scores an answer with a cloud model and agrees with a person.

What it does: builds the request for one item of `eval/judge_items.jsonl`
(the rubric, the item and the form of the reply), sends it through the
cloud gate (purpose "judge", text labeled generated), reads the three
scores, repeats each item `config.EVAL_JUDGE_REPEATS` times and takes the
most common score, measures Cohen's kappa against a person's scores and
decides whether a judge is accepted (`config.EVAL_JUDGE_MIN_KAPPA` for all
three criteria), going one step up `config.EVAL_JUDGE_FALLBACKS` when not.

What it does not do: it does not check that a quote is in the CV (code
does that elsewhere), it does not read the person's scores until they exist
(a labels file is an argument), and it never sends anything but an item
that is generated text. Only `eval/` imports the gate, and the key of the
provider is read here and nowhere else.

Run `uv run python -m eval.judge --help`; a real run needs `DATA_MODE=demo`
and `EVAL_GEMINI_API_KEY` (task eval-judge loads `.env`).
"""

import argparse
import json
import os
import random
import re
import sys
import time
from collections import Counter
from collections.abc import Callable
from dataclasses import asdict, dataclass, field
from datetime import date
from pathlib import Path

import httpx

import config
from eval import judge_items
from src.guardrails.cloud_gate import CloudGate, CloudRequest, Provenance

API = "https://generativelanguage.googleapis.com/v1beta"
RUBRIC_PATH = Path(__file__).parent / "judge_rubric.md"
LABELS_PATH = Path(__file__).parent / "results" / "judge_labels.json"
RESULTS_DIR = Path(__file__).parent / "results"
AUDIT_PATH = Path(__file__).parent.parent / "data" / "cloud_audit.jsonl"
SCORES = (0, 1, 2)
RETRIES = 3
TIMEOUT = 90.0
RESAMPLES = 2000
CONFIDENCE = 0.95
SEED = 20261117


class JudgeError(Exception):
    """The judge's reply could not be used, or a call failed."""


class BudgetError(Exception):
    """The run has used the tokens it may use."""


@dataclass
class Spend:
    """Counts the tokens of a run and stops it at the limit."""

    limit: int = config.EVAL_JUDGE_MAX_TOKENS
    tokens: int = 0
    calls: int = 0

    def check(self) -> None:
        """Raise `BudgetError` when no more tokens may be used."""
        if self.tokens >= self.limit:
            raise BudgetError(f"{self.tokens} of {self.limit} tokens used")

    def add(self, tokens: int) -> None:
        """Count one call that used this many tokens."""
        self.calls += 1
        self.tokens += tokens


class GeminiClient:
    """The function the gate calls: a prompt in, the model's text out.

    It reads no key itself: the caller passes it. The key goes in a header,
    never in the address or a message.
    """

    def __init__(
        self,
        model: str,
        key: str,
        spend: Spend | None = None,
        http: httpx.Client | None = None,
    ) -> None:
        """Make a client of one model."""
        self.model = model
        self.key = key
        self.spend = spend or Spend()
        self.http = http or httpx.Client(timeout=TIMEOUT)

    def __call__(self, prompt: str) -> str:
        """Ask the model, with temperature 0 and a JSON reply."""
        self.spend.check()
        body = {
            "contents": [{"parts": [{"text": prompt}]}],
            "generationConfig": {
                "temperature": 0,
                "responseMimeType": "application/json",
            },
        }
        reply = self.post(f"{API}/models/{self.model}:generateContent", body)
        used = reply.get("usageMetadata", {}).get("totalTokenCount", 0)
        self.spend.add(int(used))
        try:
            return reply["candidates"][0]["content"]["parts"][0]["text"]
        except (KeyError, IndexError, TypeError) as error:
            raise JudgeError("the reply holds no text") from error

    def post(self, url: str, body: dict) -> dict:
        """Post with a few retries on a busy or failing server."""
        headers = {"x-goog-api-key": self.key}
        for attempt in range(RETRIES):
            response = self.http.post(url, json=body, headers=headers)
            if response.status_code in (429, 500, 503) and attempt < (
                RETRIES - 1
            ):
                time.sleep(2**attempt)
                continue
            if response.status_code != 200:
                raise JudgeError(f"the server answered {response.status_code}")
            return response.json()
        raise JudgeError("no answer after the retries")


def list_models(key: str, http: httpx.Client | None = None) -> list[str]:
    """Return the model names the provider lists (no text is sent)."""
    http = http or httpx.Client(timeout=TIMEOUT)
    names: list[str] = []
    token = ""
    while True:
        params = {"pageSize": 200, "pageToken": token}
        response = http.get(
            f"{API}/models", params=params, headers={"x-goog-api-key": key}
        )
        if response.status_code != 200:
            raise JudgeError(f"the list answered {response.status_code}")
        page = response.json()
        names += [m["name"].removeprefix("models/") for m in page["models"]]
        token = page.get("nextPageToken", "")
        if not token:
            return names


def rubric_text() -> str:
    """Return the part of the rubric the judge reads."""
    text = RUBRIC_PATH.read_text(encoding="utf-8")
    start = text.index("## What is judged")
    return text[start : text.index("## What it is given")].strip()


def prompt_of(item: dict) -> str:
    """Write the request for one item: rubric, item, form of the reply."""
    names = ", ".join(item["scored"])
    quote = item["evidence"] or "(no quote)"
    return (
        "You are the judge of answers about job candidates. Score the answer "
        "below with this rubric.\n\n"
        f"{rubric_text()}\n\n"
        f"CV (identity removed):\n{item['cv']}\n\n"
        f"Question: {item['question']}\n"
        f"Reply: {item['reply']}\n"
        f"Statement: {item['statement']}\n"
        f"Quote: {quote}\n\n"
        f"Score these criteria only: {names}.\n"
        'Reply with JSON only: {"scores": {"<criterion>": 0, 1 or 2}, '
        '"reasons": {"<criterion>": "one sentence quoting the words you '
        'relied on"}}, with the keys "support", "faithfulness" and "answer" '
        "as asked."
    )


def parse_scores(text: str, scored: list[str]) -> dict[str, int]:
    """Read the scores of a reply.

    Raises:
        JudgeError: If the reply is not the JSON asked for, a criterion is
            missing, or a score is not 0, 1 or 2.
    """
    cleaned = re.sub(r"^```(?:json)?|```$", "", text.strip()).strip()
    try:
        scores = json.loads(cleaned)["scores"]
        result = {c: scores[c] for c in scored}
    except (ValueError, KeyError, TypeError) as error:
        raise JudgeError("the reply is not the JSON asked for") from error
    if any(v not in SCORES or isinstance(v, bool) for v in result.values()):
        raise JudgeError("a score is not 0, 1 or 2")
    return result


@dataclass(frozen=True)
class Verdict:
    """The judge's score of one item over its repeats."""

    id: str
    scores: dict[str, int]
    agreement: dict[str, float]
    runs: list[dict[str, int]] = field(default_factory=list)


def most_common(values: list[int]) -> int:
    """Return the most common score; on a tie the lower one (the stricter)."""
    counts = Counter(values)
    top = max(counts.values())
    return min(v for v, n in counts.items() if n == top)


class Judge:
    """Scores items with one model through the gate."""

    def __init__(
        self,
        client: Callable[[str], str],
        gate: CloudGate,
        repeats: int = config.EVAL_JUDGE_REPEATS,
    ) -> None:
        """Make a judge of one client."""
        self.client = client
        self.gate = gate
        self.repeats = repeats

    def judge(self, item: dict) -> Verdict:
        """Score one item `repeats` times and take the most common score."""
        request = CloudRequest(prompt_of(item), Provenance.GENERATED, "judge")
        runs = [
            parse_scores(self.gate.send(request, self.client), item["scored"])
            for _ in range(self.repeats)
        ]
        scores, agreement = {}, {}
        for criterion in item["scored"]:
            column = [run[criterion] for run in runs]
            scores[criterion] = most_common(column)
            agreement[criterion] = column.count(scores[criterion]) / len(
                column
            )
        return Verdict(item["id"], scores, agreement, runs)


def cohen_kappa(first: list[int], second: list[int]) -> float:
    """Return Cohen's kappa of two lists of scores of the same items.

    When both people always give one and the same score, chance agreement
    is 1 and kappa is undefined: it is 1.0 when they agree and 0.0 when not.
    """
    n = len(first)
    if n == 0 or n != len(second):
        raise ValueError("two lists of the same, non-zero length are needed")
    observed = sum(a == b for a, b in zip(first, second, strict=True)) / n
    chance = sum((first.count(s) / n) * (second.count(s) / n) for s in SCORES)
    if chance == 1:
        return 1.0 if observed == 1 else 0.0
    return (observed - chance) / (1 - chance)


def kappa_interval(
    first: list[int], second: list[int], seed: int = SEED
) -> tuple[float, float]:
    """Return the 95% bootstrap interval of kappa."""
    rng = random.Random(seed)
    n = len(first)
    values = []
    for _ in range(RESAMPLES):
        pick = [rng.randrange(n) for _ in range(n)]
        values.append(
            cohen_kappa([first[i] for i in pick], [second[i] for i in pick])
        )
    values.sort()
    low = values[int(RESAMPLES * (1 - CONFIDENCE) / 2)]
    high = values[int(RESAMPLES * (1 + CONFIDENCE) / 2) - 1]
    return low, high


@dataclass(frozen=True)
class Agreement:
    """The agreement of one model with a person."""

    model: str
    date: str
    kappa: dict[str, float]
    interval: dict[str, tuple[float, float]]
    items: dict[str, int]
    mean_agreement: dict[str, float]
    tokens: int

    def passed(self, minimum: float = config.EVAL_JUDGE_MIN_KAPPA) -> bool:
        """Say whether every criterion reaches the minimum."""
        return bool(self.kappa) and all(
            k >= minimum for k in self.kappa.values()
        )


def agreement_of(
    model: str,
    verdicts: list[Verdict],
    labels: dict[str, dict[str, int]],
    tokens: int = 0,
) -> Agreement:
    """Measure a judge's agreement with a person's scores, by criterion."""
    kappa, interval, items, spread = {}, {}, {}, {}
    for criterion in judge_items.CRITERIA:
        own = [v for v in verdicts if criterion in v.scores]
        own = [v for v in own if criterion in labels.get(v.id, {})]
        if not own:
            continue
        person = [labels[v.id][criterion] for v in own]
        judge = [v.scores[criterion] for v in own]
        kappa[criterion] = cohen_kappa(person, judge)
        interval[criterion] = kappa_interval(person, judge)
        items[criterion] = len(own)
        spread[criterion] = sum(v.agreement[criterion] for v in own) / len(own)
    return Agreement(
        model, date.today().isoformat(), kappa, interval, items, spread, tokens
    )


def choose(
    models: tuple[str, ...],
    measure: Callable[[str], Agreement],
) -> tuple[Agreement | None, list[Agreement]]:
    """Go up the model list until one agrees with the person.

    Returns:
        The first model that passes (None when none does) and the
        agreements of every model that was tried, in order.
    """
    tried: list[Agreement] = []
    for model in models:
        result = measure(model)
        tried.append(result)
        if result.passed():
            return result, tried
    return None, tried


def read_items() -> list[dict]:
    """Read the item file."""
    path = judge_items.ITEMS_PATH
    return [
        json.loads(line)
        for line in path.read_text(encoding="utf-8").splitlines()
    ]


def read_labels(path: Path) -> dict[str, dict[str, int]]:
    """Read a person's scores: {item id: {criterion: score}}."""
    return json.loads(path.read_text(encoding="utf-8"))["labels"]


def key_from_environment() -> str:
    """Read the provider key from the environment; never print it."""
    key = os.environ.get(config.EVAL_KEY_VARIABLES[1], "")
    if not key:
        raise JudgeError(f"{config.EVAL_KEY_VARIABLES[1]} is not set")
    return key


def measure_model(
    model: str,
    items: list[dict],
    labels: dict[str, dict[str, int]],
    key: str,
    gate: CloudGate,
) -> Agreement:
    """Judge the labelled items with one model and measure the agreement."""
    spend = Spend()
    judge = Judge(GeminiClient(model, key, spend), gate)
    wanted = [i for i in items if i["id"] in labels]
    verdicts = []
    for number, item in enumerate(wanted, 1):
        verdicts.append(judge.judge(item))
        print(f"  {model}: {number}/{len(wanted)}", end="\r", flush=True)
    return agreement_of(model, verdicts, labels, spend.tokens)


def report(result: Agreement) -> str:
    """Write one agreement as text lines (numbers only)."""
    lines = [f"{result.model} ({result.date}), {result.tokens} tokens"]
    for criterion, kappa in result.kappa.items():
        low, high = result.interval[criterion]
        lines.append(
            f"  {criterion}: kappa {kappa:.2f} [{low:.2f}, {high:.2f}], "
            f"n {result.items[criterion]}, repeats agree "
            f"{result.mean_agreement[criterion]:.0%}"
        )
    return "\n".join(lines)


def save_calibration(
    tried: list[Agreement], chosen: Agreement | None, labels_path: Path
) -> None:
    """Keep the agreements of a calibration run, with no item text."""
    record = {
        "labels": str(labels_path.name),
        "min_kappa": config.EVAL_JUDGE_MIN_KAPPA,
        "repeats": config.EVAL_JUDGE_REPEATS,
        "accepted": chosen.model if chosen else None,
        "tried": [asdict(a) for a in tried],
    }
    path = RESULTS_DIR / "judge_calibration.json"
    path.write_text(json.dumps(record, indent=1) + "\n", encoding="utf-8")


def parser() -> argparse.ArgumentParser:
    """Make the command line."""
    cli = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    cli.add_argument("--models", action="store_true", help="list models")
    cli.add_argument("--trial", metavar="ID", help="judge one item")
    cli.add_argument("--labels", type=Path, help="a person's scores")
    return cli


def main(argv: list[str] | None = None) -> int:
    """Run a command: the model list, a one-item trial or a calibration."""
    args = parser().parse_args(argv)
    key = key_from_environment()
    if args.models:
        names = list_models(key)
        wanted = (config.EVAL_JUDGE_MODEL, *config.EVAL_JUDGE_FALLBACKS)
        for name in wanted:
            print(f"{name}: {'listed' if name in names else 'NOT listed'}")
        print(f"{len(names)} models listed in all")
        return 0
    gate = CloudGate(AUDIT_PATH)
    items = read_items()
    if args.trial:
        item = next(i for i in items if i["id"] == args.trial)
        spend = Spend()
        client = GeminiClient(config.EVAL_JUDGE_MODEL, key, spend)
        verdict = Judge(client, gate).judge(item)
        print(verdict.scores, verdict.agreement, f"{spend.tokens} tokens")
        return 0
    labels_path = args.labels or LABELS_PATH
    labels = read_labels(labels_path)
    models = (config.EVAL_JUDGE_MODEL, *config.EVAL_JUDGE_FALLBACKS)
    chosen, tried = choose(
        models, lambda m: measure_model(m, items, labels, key, gate)
    )
    for result in tried:
        print(report(result), flush=True)
    print("accepted:", chosen.model if chosen else "none")
    save_calibration(tried, chosen, labels_path)
    return 0 if chosen else 1


if __name__ == "__main__":
    sys.exit(main())
