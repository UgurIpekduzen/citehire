"""Whether the quote behind a judgement supports it, as a person reads it.

`make` judges the development ranking examples of the golden set the way the
application does (extraction, then the judge with its second question) and
draws a random sample of the judgements that carry a quote. `label` serves a
page on this machine where a person marks each one; every click is saved.
`report` counts the marks and writes `eval/results/citation_check.md`.

What it does not do: it asks no model for an opinion and shows none, so the
person labels without a suggestion. It reads the development side only, the
side the judge's rules were shaped on, and it sends nothing anywhere. The
CVs are the golden set's own, written by hand, with no identity.

Run `task eval-citations -- make` (needs `task up` and the GPU, about ten
minutes), then `-- label`, then `-- report`.
"""

import argparse
import json
import math
import random
import sys
from collections import Counter
from functools import partial
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from eval import golden, run_eval
from src import model_busy
from src.knowledge import job_posting, ranking, requirement_match

RESULTS = Path(__file__).resolve().parent / "results"
SAMPLE_PATH = RESULTS / "citation_sample.jsonl"
LABELS_PATH = RESULTS / "citation_labels.json"
REPORT_PATH = RESULTS / "citation_check.md"
PAGE_PATH = Path(__file__).resolve().parent / "citation_page.html"

# About half an hour of a person's time, and an interval of about six points
# each way around a share near 90%.
SAMPLE_SIZE = 100
# Fixed so that the same judgements give the same sample again.
SEED = 20261209
PORT = 8010
ANSWERS = ("yes", "no", "unsure")
TARGET = 0.90


def claims(
    example: golden.RankingExample,
    extract=job_posting.extract,
    judge=requirement_match.judge_each,
) -> list[dict]:
    """Return the judgements of one example that rest on a quote."""
    requirements = list(extract(example.posting_text).requirements)
    found = []
    for place, candidate in enumerate(example.candidates, start=1):
        model_busy.wait_while_busy()
        text = ranking.judged_text(example.posting_text, candidate.cv_text)
        result = judge(requirements, text, review=True)
        print(f"  {example.id}: CV {place}", flush=True)
        for requirement, judgement in zip(
            requirements, result.judgements, strict=True
        ):
            # "unknown" claims nothing, so there is nothing to support.
            if judgement.status == "unknown" or not judgement.quote:
                continue
            found.append(
                {
                    "example": example.id,
                    "candidate": place,
                    "requirement": requirement.skill,
                    "required": requirement.importance == "required",
                    "years": requirement.min_years,
                    "status": judgement.status,
                    "quote": judgement.quote,
                    "cv": text,
                    "posting": example.posting_text,
                }
            )
    return found


def sample(found: list[dict], size: int = SAMPLE_SIZE) -> list[dict]:
    """Draw a numbered random sample, every claim with the same chance."""
    picked = random.Random(SEED).sample(found, min(size, len(found)))
    return [{"id": f"Q{n:03d}", **claim} for n, claim in enumerate(picked, 1)]


def read_sample(path: Path = SAMPLE_PATH) -> list[dict]:
    """Read the sample that `make` wrote."""
    lines = path.read_text(encoding="utf-8").splitlines()
    return [json.loads(line) for line in lines if line.strip()]


def read_labels(path: Path = LABELS_PATH) -> dict[str, str]:
    """Read the person's marks, empty when there are none yet."""
    if not path.exists():
        return {}
    return json.loads(path.read_text(encoding="utf-8"))["labels"]


def save_label(item: str, answer: str, path: Path = LABELS_PATH) -> None:
    """Keep one mark, replacing the file only when it is complete."""
    if answer not in ANSWERS:
        raise ValueError(f"the answer is one of {ANSWERS}")
    labels = read_labels(path) | {item: answer}
    temporary = path.with_suffix(".tmp")
    temporary.write_text(
        json.dumps({"labeled_by": "owner", "labels": labels}, indent=1) + "\n",
        encoding="utf-8",
    )
    temporary.replace(path)


class LabelPage(BaseHTTPRequestHandler):
    """Serve the labeling page and keep each answer."""

    def __init__(self, *args, sample_path: Path, labels_path: Path, **kwargs):
        """Remember where the sample and the marks are."""
        self.sample_path = sample_path
        self.labels_path = labels_path
        # The base class handles the request inside its own constructor.
        super().__init__(*args, **kwargs)

    def log_message(self, *args) -> None:
        """Stay quiet: a line for each click says nothing."""

    def _ours(self) -> bool:
        # A page of another site must not read the sample or write a mark.
        host = self.headers.get("Host", "").split(":")[0]
        return host in ("127.0.0.1", "localhost")

    def _send(self, body: bytes, kind: str) -> None:
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", f"{kind}; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self) -> None:
        """Give the page, or the sample with the marks made so far."""
        if not self._ours():
            self.send_error(HTTPStatus.FORBIDDEN)
        elif self.path == "/":
            self._send(PAGE_PATH.read_bytes(), "text/html")
        elif self.path == "/items":
            state = {
                "items": read_sample(self.sample_path),
                "labels": read_labels(self.labels_path),
            }
            self._send(json.dumps(state).encode(), "application/json")
        else:
            self.send_error(HTTPStatus.NOT_FOUND)

    def do_POST(self) -> None:
        """Keep the answer for one item."""
        # A form of another site cannot send this content type unasked.
        if not self._ours() or (
            self.headers.get("Content-Type") != "application/json"
        ):
            self.send_error(HTTPStatus.FORBIDDEN)
            return
        try:
            length = int(self.headers.get("Content-Length", 0))
            body = json.loads(self.rfile.read(length))
            known = {row["id"] for row in read_sample(self.sample_path)}
            if body["id"] not in known:
                raise ValueError("no such item")
            save_label(body["id"], body["answer"], self.labels_path)
        except (ValueError, KeyError, TypeError):
            self.send_error(HTTPStatus.BAD_REQUEST)
            return
        self._send(b"{}", "application/json")


def wilson(hits: int, total: int, z: float = 1.96) -> tuple[float, float]:
    """Return the 95% Wilson interval of a share."""
    if not total:
        return 0.0, 1.0
    share = hits / total
    base = 1 + z * z / total
    middle = share + z * z / (2 * total)
    spread = z * math.sqrt(
        share * (1 - share) / total + z * z / (4 * total * total)
    )
    return (middle - spread) / base, (middle + spread) / base


def report(items: list[dict], labels: dict[str, str]) -> str:
    """Write the result of the marked items as a short document."""
    marked = [row for row in items if row["id"] in labels]
    counts = Counter(labels[row["id"]] for row in marked)
    total = len(marked)
    low, high = wilson(counts["yes"], total)
    share = counts["yes"] / total if total else 0.0
    lines = [
        "# Does the quote support the judgement?",
        "",
        "A person read the requirement, the judgement and its quote (the CV "
        "one click away) and marked whether the quote supports it. No model "
        "suggestion was shown. For a requirement of years the quote is the "
        "line of one counted job and the total may come from several. The "
        "sample was drawn at random from the judgements with a quote on the "
        "development side of the golden set (hand-written English CVs).",
        "",
        f"**Supported: {counts['yes']} of {total} ({share:.1%}), 95% interval "
        f"{low:.1%} to {high:.1%}.** Not supported: {counts['no']}. Unsure: "
        f"{counts['unsure']}, counted as not supported. The target is "
        f"{TARGET:.0%} or more.",
        "",
        "| Judgement | Marked | Supported | Not supported | Unsure |",
        "|---|---|---|---|---|",
    ]
    for status in ("met", "partial", "not_met"):
        of = Counter(
            labels[row["id"]] for row in marked if row["status"] == status
        )
        lines.append(
            f"| {status} | {sum(of.values())} | {of['yes']} | {of['no']} | "
            f"{of['unsure']} |"
        )
    wrong = [row for row in marked if labels[row["id"]] != "yes"]
    if wrong:
        lines += [
            "",
            "## Not supported or unsure",
            "",
            "| Item | Example | Requirement | Judgement | Quote | Mark |",
            "|---|---|---|---|---|---|",
        ]
        for row in wrong:
            quote = " ".join(row["quote"].split()).replace("|", "/")
            lines.append(
                f"| {row['id']} | {row['example']} | {row['requirement']} | "
                f"{row['status']} | {quote} | {labels[row['id']]} |"
            )
    lines += [
        "",
        "## Limits",
        "",
        "- One person, one pass.",
        "- The development side is the side the judge's rules were shaped on.",
        "- Made-up CVs, written plainly: real CVs are not measured.",
    ]
    return "\n".join(lines) + "\n"


def make() -> int:
    """Judge the development examples and write the sample."""
    if LABELS_PATH.exists():
        print(
            "There are marks already; a new sample would orphan them. "
            f"Move {LABELS_PATH.name} away first."
        )
        return 1
    found = []
    for example in run_eval.ranking_examples(golden.load(), "dev"):
        found += claims(example)
    picked = sample(found)
    SAMPLE_PATH.write_text(
        "".join(json.dumps(row, ensure_ascii=False) + "\n" for row in picked),
        encoding="utf-8",
    )
    print(f"{len(picked)} of {len(found)} judgements with a quote")
    return 0


def label() -> int:
    """Serve the labeling page on this machine until stopped."""
    handler = partial(
        LabelPage, sample_path=SAMPLE_PATH, labels_path=LABELS_PATH
    )
    with ThreadingHTTPServer(("127.0.0.1", PORT), handler) as server:
        print(f"label at http://127.0.0.1:{PORT}/ (Ctrl+C stops)", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
    return 0


def write_report() -> int:
    """Write the report from the saved marks."""
    text = report(read_sample(), read_labels())
    REPORT_PATH.write_text(text, encoding="utf-8")
    print(text)
    return 0


def main(argv: list[str] | None = None) -> int:
    """Run one step of the check."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("step", choices=["make", "label", "report"])
    step = parser.parse_args(argv).step
    return {"make": make, "label": label, "report": write_report}[step]()


if __name__ == "__main__":
    sys.exit(main())
