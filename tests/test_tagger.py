"""The optional name tagger: cuts, fail closed, and what is kept off.

A stand-in server plays the tagger (the real one needs the model); the
client, the cut and the refusal are the project's own code.
"""

import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

import config
from src.api.app import create_app
from src.identity import intake, tagger

TEXT = "Backend Developer\nI worked with ayse yilmaz on the move.\n"
NAME_SPAN = {"start": 29, "end": 40, "label": "person", "score": 0.97}


def span_of(text: str, value: str, label: str = "person", score: float = 0.97):
    start = text.index(value)
    return {
        "start": start,
        "end": start + len(value),
        "label": label,
        "score": score,
    }


class Stand(BaseHTTPRequestHandler):
    """A tagger that answers with the spans it was given."""

    spans: list = []
    seen: list = []

    def do_POST(self) -> None:  # noqa: N802
        if self.headers.get("x-tagger-token") != "secret":
            self.send_response(403)
            self.end_headers()
            return
        body = json.loads(self.rfile.read(int(self.headers["content-length"])))
        Stand.seen.append(body["text"])
        reply = json.dumps({"spans": Stand.spans}).encode()
        self.send_response(200)
        self.end_headers()
        self.wfile.write(reply)

    def log_message(self, *args: object) -> None:
        pass


@pytest.fixture
def server(tmp_path: Path, monkeypatch):
    """A stand-in tagger on a free port, switched on in the settings."""
    httpd = HTTPServer(("127.0.0.1", 0), Stand)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    token = tmp_path / "token"
    token.write_text("secret")
    monkeypatch.setattr(
        config, "TAGGER_URL", f"http://127.0.0.1:{httpd.server_port}"
    )
    monkeypatch.setattr(config, "TAGGER_TOKEN_PATH", token)
    monkeypatch.setenv(config.TAGGER_VARIABLE, "1")
    Stand.spans, Stand.seen = [], []
    yield Stand
    httpd.shutdown()


def test_off_by_default_nothing_is_asked(monkeypatch) -> None:
    monkeypatch.delenv(config.TAGGER_VARIABLE, raising=False)
    assert tagger.apply(TEXT) == TEXT


def test_a_span_above_the_threshold_is_cut(server) -> None:
    server.spans = [span_of(TEXT, "ayse yilmaz")]
    assert "ayse yilmaz" not in tagger.apply(TEXT)
    assert "[NAME]" in tagger.apply(TEXT)


def test_a_span_below_the_threshold_is_kept(server) -> None:
    server.spans = [span_of(TEXT, "ayse yilmaz", score=0.6)]
    assert tagger.apply(TEXT) == TEXT


def test_a_span_with_a_line_break_is_kept(server) -> None:
    server.spans = [span_of(TEXT, "Developer\nI worked")]
    assert tagger.apply(TEXT) == TEXT


def test_a_span_on_a_placeholder_is_kept() -> None:
    text = "Mentor: [NAME] at work"
    spans = [span_of(text, "[NAME]")]
    assert tagger.cut(text, spans, 0.9) == text


def test_two_spans_are_cut_from_the_end() -> None:
    text = "Ayse Yilmaz and Mehmet Demir"
    spans = [span_of(text, "Ayse Yilmaz"), span_of(text, "Mehmet Demir")]
    assert tagger.cut(text, spans, 0.9) == "[NAME] and [NAME]"


def test_an_overlap_is_cut_once() -> None:
    text = "Ayse Yilmaz works"
    spans = [span_of(text, "Ayse Yilmaz"), span_of(text, "Yilmaz")]
    assert tagger.cut(text, spans, 0.9) == "[NAME] works"


def test_a_wrong_token_is_refused(server, tmp_path, monkeypatch) -> None:
    bad = tmp_path / "bad"
    bad.write_text("not-the-token")
    monkeypatch.setattr(config, "TAGGER_TOKEN_PATH", bad)
    with pytest.raises(tagger.TaggerError):
        tagger.ask(TEXT)


def test_a_missing_server_is_an_error(monkeypatch, tmp_path) -> None:
    token = tmp_path / "token"
    token.write_text("secret")
    monkeypatch.setattr(config, "TAGGER_URL", "http://127.0.0.1:9")
    monkeypatch.setattr(config, "TAGGER_TOKEN_PATH", token)
    monkeypatch.setenv(config.TAGGER_VARIABLE, "1")
    with pytest.raises(tagger.TaggerError):
        tagger.apply(TEXT)


def test_a_missing_token_file_is_an_error(monkeypatch, tmp_path) -> None:
    monkeypatch.setattr(config, "TAGGER_TOKEN_PATH", tmp_path / "none")
    monkeypatch.setenv(config.TAGGER_VARIABLE, "1")
    with pytest.raises(tagger.TaggerError):
        tagger.apply(TEXT)


def test_prepare_cuts_after_the_rules(server) -> None:
    text = "Ayse Yilmaz\nayse@example.com\nI worked with mehmet demir.\n"
    server.spans = []
    first = intake.prepare(text)
    assert "ayse@example.com" not in first.content
    server.spans = [span_of(first.content, "mehmet demir")]
    second = intake.prepare(text)
    assert "mehmet demir" not in second.content


def test_the_tagger_sees_only_text_the_rules_cleaned(server) -> None:
    text = "Ayse Yilmaz\nayse@example.com | +90 532 111 22 33\nPython.\n"
    intake.prepare(text)
    seen = server.seen[0]
    assert "ayse@example.com" not in seen and "532" not in seen


def test_a_cv_is_refused_when_the_tagger_is_down(
    monkeypatch, tmp_path
) -> None:
    token = tmp_path / "token"
    token.write_text("secret")
    monkeypatch.setattr(config, "TAGGER_URL", "http://127.0.0.1:9")
    monkeypatch.setattr(config, "TAGGER_TOKEN_PATH", token)
    monkeypatch.setenv(config.TAGGER_VARIABLE, "1")
    store = intake.Store(
        tmp_path / "id.db", "tagger-test-passphrase-" + "k" * 20
    )
    app = create_app(store)
    with TestClient(app, base_url="http://127.0.0.1") as client:
        reply = client.post("/cvs", json={"text": "Ayse Yilmaz\nPython.\n"})
        assert reply.status_code == 503
        assert client.get("/cvs").json() == []
    store.close()


def test_the_weights_are_loaded_by_the_library_only() -> None:
    """No pickle or `torch.load` of ours: GLiNER loads weights_only."""
    for name in ("serve.py", "fetch.py"):
        code = (Path(config.__file__).parent / "tagger" / name).read_text()
        assert "import pickle" not in code and "torch.load(" not in code


def test_every_weight_file_has_a_pinned_hash() -> None:
    code = (Path(config.__file__).parent / "tagger" / "fetch.py").read_text()
    for name in ("pii/pytorch_model.bin", "mdeberta/pytorch_model.bin"):
        assert f'"{name}"' in code


def test_every_tagger_package_is_locked_with_hashes() -> None:
    root = Path(config.__file__).parent / "tagger"
    lines = (root / "requirements.txt").read_text().split("\n")
    pinned = [
        n
        for n, line in enumerate(lines)
        if "==" in line and line[:1].isalnum()
    ]
    assert len(pinned) > 20
    for n in pinned:
        assert "--hash=sha256:" in lines[n + 1]


def test_the_revisions_are_full_commit_hashes() -> None:
    import re

    code = (Path(config.__file__).parent / "tagger" / "fetch.py").read_text()
    revisions = re.findall(r'"([0-9a-f]{40})"', code)
    assert len(revisions) == 2
