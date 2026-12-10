"""Tests of the citation check: the sample, the marks, the page, the report.

No model is asked: the judgements are made up here.
"""

import json
import threading
import urllib.error
import urllib.request
from functools import partial
from http.server import ThreadingHTTPServer
from types import SimpleNamespace

import pytest

from eval import citation_check
from src.knowledge.job_posting import Requirement
from src.knowledge.requirement_match import Judgement


def row(item: str, status: str = "met") -> dict:
    """Make one sampled claim."""
    return {
        "id": item,
        "example": "ranking-000",
        "requirement": "Python",
        "status": status,
        "quote": "Wrote Python services",
        "cv": "Wrote Python services",
        "posting": "Python",
    }


def two_judgements(requirements, cv, review):
    """Judge one requirement with a quote and one as unknown."""
    assert review
    judgements = (
        Judgement("Python", "met", "Wrote Python services"),
        Judgement("Go", "unknown", ""),
    )
    return SimpleNamespace(judgements=judgements)


def test_claims_skip_what_claims_nothing():
    """A judgement with no quote or an unknown one is not sampled."""
    requirements = [
        Requirement(skill=name, importance="required", quote=name)
        for name in ("Python", "Go")
    ]
    example = SimpleNamespace(
        id="ranking-000",
        posting_text="Python and Go",
        candidates=[SimpleNamespace(cv_text="Wrote Python services")],
    )
    found = citation_check.claims(
        example,
        extract=lambda _: SimpleNamespace(requirements=requirements),
        judge=two_judgements,
    )
    assert [c["requirement"] for c in found] == ["Python"]
    assert found[0]["required"]


def test_sample_is_the_same_every_time():
    """The seed fixes the sample, and the items are numbered in order."""
    found = [{"quote": str(n)} for n in range(30)]
    picked = citation_check.sample(found, 5)
    assert picked == citation_check.sample(found, 5)
    assert [p["id"] for p in picked] == [f"Q00{n}" for n in range(1, 6)]


def test_report_counts_unsure_as_not_supported(tmp_path):
    """Only a yes is support; the rest is listed."""
    items = [row("Q001"), row("Q002"), row("Q003", "partial"), row("Q004")]
    labels = {"Q001": "yes", "Q002": "no", "Q003": "unsure"}
    text = citation_check.report(items, labels)
    assert "Supported: 1 of 3 (33.3%)" in text
    assert "| partial | 1 | 0 | 0 | 1 |" in text
    assert "Q002" in text and "Q004" not in text


def test_mark_is_replaced_not_added(tmp_path):
    """Marking an item again keeps the later answer only."""
    path = tmp_path / "labels.json"
    citation_check.save_label("Q001", "no", path)
    citation_check.save_label("Q001", "yes", path)
    assert citation_check.read_labels(path) == {"Q001": "yes"}
    with pytest.raises(ValueError):
        citation_check.save_label("Q001", "maybe", path)


@pytest.fixture
def page(tmp_path):
    """Serve the labeling page on a free port."""
    sample = tmp_path / "sample.jsonl"
    sample.write_text(json.dumps(row("Q001")) + "\n", encoding="utf-8")
    labels = tmp_path / "labels.json"
    handler = partial(
        citation_check.LabelPage, sample_path=sample, labels_path=labels
    )
    with ThreadingHTTPServer(("127.0.0.1", 0), handler) as server:
        thread = threading.Thread(target=server.serve_forever)
        thread.start()
        yield f"http://127.0.0.1:{server.server_port}", labels
        server.shutdown()
        thread.join()


def post(url: str, body: dict, headers: dict) -> int:
    """Send a mark and return the status."""
    request = urllib.request.Request(
        url + "/label", json.dumps(body).encode(), headers
    )
    try:
        with urllib.request.urlopen(request) as reply:
            return reply.status
    except urllib.error.HTTPError as error:
        return error.code


def test_page_keeps_a_mark(page):
    """A click of the page's own kind is saved and read back."""
    url, labels = page
    json_type = {"Content-Type": "application/json"}
    assert post(url, {"id": "Q001", "answer": "yes"}, json_type) == 200
    with urllib.request.urlopen(url + "/items") as reply:
        assert json.load(reply)["labels"] == {"Q001": "yes"}


@pytest.mark.parametrize(
    "body, headers, status",
    [
        ({"id": "Q001", "answer": "yes"}, {"Content-Type": "text/plain"}, 403),
        (
            {"id": "Q001", "answer": "yes"},
            {"Content-Type": "application/json", "Host": "evil.example"},
            403,
        ),
        (
            {"id": "Q999", "answer": "yes"},
            {"Content-Type": "application/json"},
            400,
        ),
    ],
)
def test_page_refuses_a_stray_mark(page, body, headers, status):
    """Another site's form, another host or an unknown item writes nothing."""
    url, labels = page
    assert post(url, body, headers) == status
    assert not labels.exists()
