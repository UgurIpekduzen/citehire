import http.server
import re
import threading
import time
from pathlib import Path

import pytest
import yaml
from fastapi.testclient import TestClient

import config
from eval import identity_cases
from src.api import health
from src.api.app import create_app
from src.api.health import OllamaState, Probes
from src.api.repository import Repository
from src.identity import intake
from tests.test_api import KEY, LOOPBACK, fake_extraction

ROOT = Path(__file__).resolve().parent.parent


def state(
    version: str = config.OLLAMA_VERSION,
    digest: str = config.LLM_MODEL_DIGEST,
    loaded: bool = True,
    pulled: bool = True,
    ocr: bool = True,
) -> OllamaState:
    models = []
    if pulled:
        models.append({"name": config.LLM_MODEL, "digest": digest})
    if ocr:
        models.append({"name": config.OCR_MODEL + ":latest", "digest": "x"})
    running = (
        [
            {
                "name": config.LLM_MODEL,
                "context_length": config.LLM_CONTEXT_LENGTH,
                "size_vram": 6 * 2**30,
            }
        ]
        if loaded
        else []
    )
    return OllamaState(version, {"models": models}, {"models": running})


def probes(
    ollama: OllamaState | None = None,
    phoenix: float | None = 0.01,
    maildev: float | None = 0.01,
    smtp: float | None = 0.01,
) -> Probes:
    pages = {
        config.PHOENIX_HEALTH_URL: phoenix,
        config.MAILDEV_HEALTH_URL: maildev,
    }
    return Probes(
        lambda: ollama,
        lambda url: pages[url],
        lambda host, port: smtp,
    )


class Services:
    """The stores of the API, as the health check looks at them."""

    def __init__(self, tmp_path: Path, broken: str | None = None) -> None:
        self.store = intake.Store(tmp_path / "id.db", KEY)
        self.repository = Repository()
        if broken == "repository":
            self.repository.close()
        if broken == "identities":
            self.store.close()
        self.identities = self.store


@pytest.fixture
def services(tmp_path: Path):
    built = Services(tmp_path)
    yield built
    built.store.close()


@pytest.fixture(autouse=True)
def retrieval_ready(monkeypatch) -> None:
    """Say the retrieval files are ready, whatever this machine holds."""
    monkeypatch.setattr(health.retrieval_model, "state", lambda: "ready")


def by_id(report: dict) -> dict:
    return {c["id"]: c for c in report["components"]}


def test_everything_up_is_ok_with_core_and_optional_parts(services) -> None:
    report = health.collect(services, probes(state()))
    assert report["status"] == "ok"
    parts = by_id(report)
    assert list(parts) == [
        "api",
        "model",
        "ocr",
        "profiles",
        "identity",
        "tools",
        "mail",
        "traces",
        "retrieval",
    ]
    assert {
        p["kind"]
        for p in parts.values()
        if p["id"] in ("mail", "traces", "retrieval")
    } == {"optional"}
    assert all(p["kind"] == "core" for p in report["components"][:6])
    assert parts["model"]["facts"] == {
        "name": config.LLM_MODEL,
        "pulled": True,
        "loaded": True,
        "context": config.LLM_CONTEXT_LENGTH,
        "vram_mib": 6144,
    }
    assert parts["identity"]["status"] == "locked"
    assert parts["tools"]["facts"] == {"tools": health.EXPECTED_TOOLS}
    assert all(c["ok"] for c in report["startup"])


@pytest.mark.parametrize(
    ("which", "part"),
    [({"phoenix": None}, "traces"), ({"maildev": 0.01, "smtp": None}, "mail")],
)
def test_a_down_optional_service_makes_the_status_degraded(
    services, which: dict, part: str
) -> None:
    report = health.collect(services, probes(state(), **which))
    assert report["status"] == "degraded"
    assert by_id(report)[part]["status"] == "down"
    # The core is untouched.
    assert all(
        p["status"] != "down"
        for p in report["components"]
        if p["kind"] == "core"
    )


def test_the_mail_part_tells_the_page_and_the_port_apart(services) -> None:
    report = health.collect(services, probes(state(), maildev=None))
    assert by_id(report)["mail"]["status"] == "ok"
    assert by_id(report)["mail"]["facts"] == {"web": False}


def test_a_model_server_that_does_not_answer_is_a_down_core(services) -> None:
    report = health.collect(services, probes(None))
    assert report["status"] == "down"
    parts = by_id(report)
    assert (
        parts["model"]["status"] == "down" and parts["ocr"]["status"] == "down"
    )
    assert (
        parts["profiles"]["status"] == "ok" and parts["api"]["status"] == "ok"
    )
    assert [c["ok"] for c in report["startup"][:3]] == [None, None, None]


def test_an_unpulled_model_is_down_ocr_model_judged_apart(
    services,
) -> None:
    report = health.collect(services, probes(state(pulled=False)))
    assert report["status"] == "down"
    assert by_id(report)["model"]["status"] == "down"
    assert by_id(report)["model"]["facts"]["pulled"] is False
    assert by_id(report)["ocr"]["status"] == "ok"
    report = health.collect(services, probes(state(ocr=False)))
    assert by_id(report)["ocr"]["status"] == "down"


def test_the_startup_checks_are_the_ones_of_the_preflight(services) -> None:
    wrong = health.collect(
        services, probes(state(version="0.1.0", digest="other"))
    )
    checks = {c["id"]: c for c in wrong["startup"]}
    assert checks["ollama_version"]["ok"] is False
    assert "running 0.1.0" in checks["ollama_version"]["detail"]
    assert checks["model_digest"]["ok"] is False
    assert checks["context_window"]["ok"] is True


def test_the_startup_checks_carry_their_values(services) -> None:
    """The interface writes a check in its language from these values."""
    wrong = health.collect(
        services, probes(state(version="0.1.0", digest="other"))
    )
    facts = {c["id"]: c["facts"] for c in wrong["startup"]}
    assert facts["ollama_version"] == {
        "running": "0.1.0",
        "pinned": config.OLLAMA_VERSION,
    }
    assert facts["model_digest"]["state"] == "differs"
    assert facts["context_window"]["configured"] == config.LLM_CONTEXT_LENGTH
    assert set(facts["data_mode"]) == {"mode"}
    down = health.collect(services, probes(None))
    assert down["startup"][0]["facts"] == {"state": "unreachable"}


def test_a_window_cannot_be_read_before_the_model_is_loaded(services) -> None:
    report = health.collect(services, probes(state(loaded=False)))
    checks = {c["id"]: c for c in report["startup"]}
    assert checks["context_window"]["ok"] is None
    assert by_id(report)["model"]["facts"]["loaded"] is False
    # Not loaded is not a failure.
    assert report["status"] == "ok"


@pytest.mark.parametrize(
    ("broken", "part"),
    [("repository", "profiles"), ("identities", "identity")],
)
def test_a_store_that_cannot_be_read_is_a_down_core(
    tmp_path: Path, broken: str, part: str
) -> None:
    services = Services(tmp_path, broken=broken)
    report = health.collect(services, probes(state()))
    assert (
        report["status"] == "down" and by_id(report)[part]["status"] == "down"
    )
    if broken == "repository":
        services.store.close()


def test_the_identity_store_is_shown_locked_with_a_count_only(
    tmp_path: Path,
) -> None:
    services = Services(tmp_path)
    case = identity_cases.make_case("classic", identity_cases.SEED)
    intake.take_in(case.text, services.store)
    report = health.collect(services, probes(state()))
    identity = by_id(report)["identity"]
    assert identity == {
        "id": "identity",
        "kind": "core",
        "status": "locked",
        "seconds": None,
        "facts": {"records": 1},
    }
    text = str(report)
    for value in (case.name, case.email, *case.phones):
        assert value not in text
    services.store.close()


def test_an_invalid_data_mode_is_reported_not_hidden(
    services, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("DATA_MODE", "sometimes")
    report = health.collect(services, probes(state()))
    assert report["mode"]["data"] == "invalid"
    assert {c["id"]: c["ok"] for c in report["startup"]}["data_mode"] is False


def test_the_cloud_pause_is_part_of_the_mode(
    services, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("CITEHIRE_CLOUD_PAUSED", "1")
    report = health.collect(services, probes(state()))
    assert report["mode"]["cloud_paused"] is True


def slow(*_args: object) -> float:
    time.sleep(0.3)
    return 0.3


def slow_ollama() -> OllamaState:
    time.sleep(0.3)
    return state()


def test_the_probes_run_together(
    services,
) -> None:
    slow_probes = Probes(slow_ollama, slow, slow)
    started = time.perf_counter()
    report = health.collect(services, slow_probes)
    assert time.perf_counter() - started < 0.8
    assert report["status"] == "ok"


# --- The real probes, against small servers of our own -------------------


class Page(http.server.BaseHTTPRequestHandler):
    def do_GET(self) -> None:
        self.send_response(200 if self.path == "/healthz" else 503)
        self.end_headers()

    def log_message(self, *args) -> None:
        pass


@pytest.fixture
def page():
    server = http.server.HTTPServer(("127.0.0.1", 0), Page)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    yield server.server_address[1]
    server.shutdown()


def test_an_answering_page_is_timed_a_silent_one_is_none(
    page: int,
) -> None:
    assert health.probe_http(f"http://127.0.0.1:{page}/healthz") > 0
    assert health.probe_http(f"http://127.0.0.1:{page}/other") is None
    assert health.probe_tcp("127.0.0.1", page) > 0


def test_a_closed_port_is_none() -> None:
    assert health.probe_http("http://127.0.0.1:1/healthz") is None
    assert health.probe_tcp("127.0.0.1", 1) is None


def refuse(path: str) -> dict:
    raise OSError("refused")


def test_a_model_server_that_fails_is_none(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(health, "get_json", refuse)
    assert health.probe_ollama() is None


# --- The same probes as Compose ------------------------------------------


def compose() -> dict:
    return yaml.safe_load((ROOT / "docker-compose.yaml").read_text())[
        "services"
    ]


def test_the_probes_are_the_ones_the_compose_health_checks_make() -> None:
    phoenix = " ".join(compose()["phoenix"]["healthcheck"]["test"])
    path = re.search(r"localhost:(\d+)(/\w+)", phoenix)
    assert path is not None
    assert (
        config.PHOENIX_HEALTH_URL
        == f"http://127.0.0.1:{path.group(1)}{path.group(2)}"
    )
    ollama = compose()["ollama"]["healthcheck"]["test"]
    assert ollama == ["CMD", "ollama", "list"]  # the tag list, as /api/tags


def test_the_mail_probes_match_the_ports_of_maildev() -> None:
    # MailDev is on the host network: its ports are its own defaults.
    assert config.MAILDEV_HEALTH_URL == "http://127.0.0.1:1080/healthz"
    assert config.DEFAULT_SMTP_PORT == 1025


# --- Through the API ------------------------------------------------------


def test_the_health_endpoint_needs_no_key(
    tmp_path: Path,
) -> None:
    store = intake.Store(tmp_path / "id.db", KEY)
    app = create_app(
        store, extractor=fake_extraction, probes=probes(state(), phoenix=None)
    )
    with TestClient(app, base_url=LOOPBACK) as client:
        reply = client.get("/health")
        assert reply.status_code == 200
        body = reply.json()
        assert body["status"] == "degraded"
        assert {c["id"] for c in body["components"]} >= {
            "api",
            "model",
            "traces",
        }
        assert body["mode"] == {
            "data": config.data_mode(),
            "cloud_paused": False,
        }
        # The checked time is a UTC time of now.
        assert body["checked_at"].endswith("+00:00")
        # Nothing here asks for the key, and no foreign page may read it.
        foreign = client.get(
            "/health", headers={"Origin": "https://evil.example"}
        )
        assert "access-control-allow-origin" not in foreign.headers
    store.close()


@pytest.mark.parametrize("found", ["missing", "damaged"])
def test_a_retrieval_model_that_is_not_whole_degrades(
    services, monkeypatch, found: str
) -> None:
    monkeypatch.setattr(health.retrieval_model, "state", lambda: found)
    report = health.collect(services, probes(state()))
    part = by_id(report)["retrieval"]
    assert report["status"] == "degraded"
    assert part["status"] == "down"
    assert part["facts"]["state"] == found
    assert part["facts"]["pulled"] is False
    check = {c["id"]: c for c in report["startup"]}["retrieval_model"]
    assert check["ok"] is False
    assert check["facts"] == {"state": found}


def test_the_retrieval_part_carries_no_path(services) -> None:
    report = health.collect(services, probes(state()))
    text = str(by_id(report)["retrieval"])
    assert str(config.EMBED_DIR) not in text
