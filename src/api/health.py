"""The health of the system, as the interface's status screen shows it.

`/health` answers from probes of the things the application stands on:

- core: the API itself, the model server (Ollama, with the model it needs),
  the OCR model, the profile store, the identity store (reported as
  locked: it is opened by the approval service only, and only its size is
  read here) and the tool server;
- optional: the e-mail catcher (MailDev) and the trace viewer (Phoenix). A
  failing optional service makes the status "degraded", never "down": the
  evaluation and the approval flow do not depend on them.

The probes are the same ones the Compose health checks make (Ollama's tag
list, Phoenix's /healthz, MailDev's /healthz and its SMTP port), so what the
screen says and what `docker ps` says agree. The checks the model server
passes at start-up (src/preflight.py) are repeated here from the cheap
parts only: the pinned version, the pinned digest and the window the server
reports; the one that runs a long prompt is left to `task check`.

What it does not do: start anything, change anything or read a CV. The
answer carries counts, names of services and the settings of the model;
no identity value, no address with a secret, no path.
"""

import asyncio
import json
import socket
import time
import urllib.error
import urllib.request
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import UTC, datetime

import config
from src import preflight
from src.knowledge import retrieval_model
from src.mcp_server.server import build_server
from src.tools.workspace import Workspace

# The tools of the agent: a different number means a tool was added or lost
# without the status screen being told.
EXPECTED_TOOLS = 5
# The download role of each component that says whether its model is there.
ROLE_OF = {"model": "model", "ocr": "ocr", "retrieval": "embedding"}


@dataclass(frozen=True)
class OllamaState:
    """What the model server answers to the three cheap questions."""

    version: str
    tags: dict
    processes: dict


@dataclass(frozen=True)
class Probes:
    """How the services are looked at; replaced by stand-ins in tests."""

    ollama: Callable[[], OllamaState | None]
    http: Callable[[str], float | None]
    tcp: Callable[[str, int], float | None]


def get_json(path: str) -> dict:
    """Ask the model server a question and read its JSON answer."""
    with urllib.request.urlopen(
        config.OLLAMA_URL + path, timeout=config.HEALTH_TIMEOUT_SECONDS
    ) as response:
        return json.loads(response.read())


def probe_ollama() -> OllamaState | None:
    """Ask the model server for its version, its models and what is loaded."""
    try:
        return OllamaState(
            get_json("/api/version")["version"],
            get_json("/api/tags"),
            get_json("/api/ps"),
        )
    except (OSError, ValueError, KeyError, urllib.error.URLError):
        return None


def probe_http(url: str) -> float | None:
    """Return the seconds a page took to answer 2xx, or None."""
    started = time.perf_counter()
    try:
        with urllib.request.urlopen(
            url, timeout=config.HEALTH_TIMEOUT_SECONDS
        ) as response:
            if not 200 <= response.status < 300:
                return None
    except (OSError, urllib.error.URLError):
        return None
    return time.perf_counter() - started


def probe_tcp(host: str, port: int) -> float | None:
    """Return the seconds a connection took, or None if it was refused."""
    started = time.perf_counter()
    try:
        with socket.create_connection(
            (host, port), timeout=config.HEALTH_TIMEOUT_SECONDS
        ):
            pass
    except OSError:
        return None
    return time.perf_counter() - started


REAL = Probes(probe_ollama, probe_http, probe_tcp)


def component(
    id: str,
    kind: str,
    status: str,
    seconds: float | None = None,
    **facts: str | int | float | bool | None,
) -> dict:
    """Make the description of one part of the system."""
    return {
        "id": id,
        "kind": kind,
        "status": status,
        "seconds": None if seconds is None else round(seconds, 3),
        "facts": facts,
    }


def model_components(state: OllamaState | None, seconds: float) -> list[dict]:
    """Describe the model server and the two models it holds."""
    if state is None:
        return [
            component("model", "core", "down"),
            component("ocr", "core", "down"),
        ]
    names = {m["name"] for m in state.tags.get("models", [])}
    loaded = [
        m
        for m in state.processes.get("models", [])
        if m["name"] == config.LLM_MODEL
    ]
    held = loaded[0] if loaded else {}
    return [
        component(
            "model",
            "core",
            "ok" if config.LLM_MODEL in names else "down",
            seconds,
            name=config.LLM_MODEL,
            pulled=config.LLM_MODEL in names,
            loaded=bool(loaded),
            context=held.get("context_length"),
            vram_mib=(
                round(held["size_vram"] / 2**20)
                if "size_vram" in held
                else None
            ),
        ),
        component(
            "ocr",
            "core",
            "ok"
            if any(n.startswith(config.OCR_MODEL) for n in names)
            else "down",
            name=config.OCR_MODEL,
            pulled=any(n.startswith(config.OCR_MODEL) for n in names),
        ),
    ]


def retrieval_component() -> dict:
    """Describe the retrieval model's files (ready, missing or damaged).

    Optional: without them a CV past the window is read as unknown, nothing
    else stops. It is not the model server's, so it is read here and not
    from Ollama.
    """
    found = retrieval_model.state()
    return component(
        "retrieval",
        "optional",
        "ok" if found == "ready" else "down",
        name=config.EMBED_REPOSITORY,
        state=found,
        pulled=found == "ready",
    )


def startup_checks(state: OllamaState | None) -> list[dict]:
    """Repeat the cheap start-up checks of the model server."""
    results: list[dict] = []
    if state is None:
        for name in ("ollama_version", "model_digest", "context_window"):
            results.append(
                {
                    "id": name,
                    "ok": None,
                    "detail": "model server not reachable",
                    "facts": {"state": "unreachable"},
                }
            )
    else:
        found = {
            "ollama_version": preflight.check_version(state.version),
            "model_digest": preflight.check_model(state.tags),
            "context_window": preflight.check_context(state.processes),
        }
        for name, result in found.items():
            # A window cannot be read before the model is loaded: that is
            # "not known", not a failure.
            known = not (
                name == "context_window" and "not loaded" in result.detail
            )
            results.append(
                {
                    "id": name,
                    "ok": result.ok if known else None,
                    "detail": result.detail,
                    "facts": result.facts,
                }
            )
    try:
        mode = config.data_mode()
        results.append(
            {
                "id": "data_mode",
                "ok": True,
                "detail": mode,
                "facts": {"mode": mode},
            }
        )
    except config.ConfigError as error:
        results.append(
            {
                "id": "data_mode",
                "ok": False,
                "detail": str(error),
                "facts": {"state": "invalid"},
            }
        )
    found = retrieval_model.state()
    results.append(
        {
            "id": "retrieval_model",
            "ok": found == "ready",
            "detail": f"retrieval model {found}",
            "facts": {"state": found},
        }
    )
    return results


def missing_roles(answer: dict) -> set[str]:
    """Return the download roles whose model the answer did not find."""
    return {
        ROLE_OF[part["id"]]
        for part in answer["components"]
        if part["id"] in ROLE_OF and part["facts"].get("pulled") is False
    }


def collect(services: object, probes: Probes = REAL) -> dict:
    """Look at every part of the system and describe it.

    Args:
        services: The API's services (its stores).
        probes: How the model server, a page and a port are probed.
    """
    host, port = config.smtp_server()
    started = time.perf_counter()
    with ThreadPoolExecutor(max_workers=4) as pool:
        ollama = pool.submit(probes.ollama)
        phoenix = pool.submit(probes.http, config.PHOENIX_HEALTH_URL)
        maildev = pool.submit(probes.http, config.MAILDEV_HEALTH_URL)
        smtp = pool.submit(probes.tcp, host, port)
        state = ollama.result()
        model_seconds = time.perf_counter() - started
        traces, page, mail_port = (
            phoenix.result(),
            maildev.result(),
            smtp.result(),
        )

    parts = [component("api", "core", "ok", 0.0)]
    parts += model_components(state, model_seconds)
    try:
        repository = services.repository
        parts.append(
            component(
                "profiles",
                "core",
                "ok",
                postings=len(repository.posting_ids()),
                cvs=len(repository.all_cvs()),
            )
        )
    except Exception:  # noqa: BLE001 - any failure of the store is "down"
        parts.append(component("profiles", "core", "down"))
    try:
        parts.append(
            component(
                "identity",
                "core",
                "locked",
                records=services.identities.count(),
            )
        )
    except Exception:  # noqa: BLE001
        parts.append(component("identity", "core", "down"))
    parts.append(tool_server())
    parts.append(
        component(
            "mail",
            "optional",
            "ok" if mail_port is not None else "down",
            mail_port,
            web=page is not None,
        )
    )
    parts.append(
        component(
            "traces",
            "optional",
            "ok" if traces is not None else "down",
            traces,
        )
    )

    parts.append(retrieval_component())

    core_down = any(
        p["kind"] == "core" and p["status"] == "down" for p in parts
    )
    optional_down = any(
        p["kind"] == "optional" and p["status"] == "down" for p in parts
    )
    return {
        "status": "down"
        if core_down
        else "degraded"
        if optional_down
        else "ok",
        "checked_at": datetime.now(UTC).isoformat(),
        "mode": {"data": data_mode(), "cloud_paused": config.cloud_paused()},
        "components": parts,
        "startup": startup_checks(state),
    }


def data_mode() -> str:
    """Return the data mode, or "invalid" for a setting the system refuses."""
    try:
        return config.data_mode()
    except config.ConfigError:
        return "invalid"


def tool_server() -> dict:
    """Check that the tool server offers the tools the agent was built for.

    The server is built, not started: it is a thin shell over the toolbox,
    and what could be wrong with it is a tool lost or added.
    """
    try:
        tools = asyncio.run(build_server(Workspace()).list_tools())
    except Exception:  # noqa: BLE001 - a server that cannot be built is down
        return component("tools", "core", "down")
    ok = len(tools) == EXPECTED_TOOLS
    return component("tools", "core", "ok" if ok else "down", tools=len(tools))
