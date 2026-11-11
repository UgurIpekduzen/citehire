import re
from pathlib import Path

import yaml

import config

COMPOSE = Path(__file__).resolve().parent.parent / "docker-compose.yaml"


def compose_text() -> str:
    return COMPOSE.read_text(encoding="utf-8")


def test_ollama_image_version_matches_config() -> None:
    found = re.search(r"image:\s*ollama/ollama:([\w.\-]+)", compose_text())
    assert found, "docker-compose.yaml has no pinned Ollama image"
    assert found.group(1) == config.OLLAMA_VERSION


def test_context_length_matches_config() -> None:
    found = re.search(r"OLLAMA_CONTEXT_LENGTH:\s*(\d+)", compose_text())
    assert found, "docker-compose.yaml does not set OLLAMA_CONTEXT_LENGTH"
    assert int(found.group(1)) == config.LLM_CONTEXT_LENGTH


def test_only_one_model_is_kept_in_memory() -> None:
    found = re.search(r"OLLAMA_MAX_LOADED_MODELS:\s*(\d+)", compose_text())
    assert found and int(found.group(1)) == 1


def test_every_service_restarts_unless_stopped() -> None:
    assert compose_text().count("restart: unless-stopped") == 3


def test_services_with_a_slow_start_have_a_healthcheck() -> None:
    # Ollama and Phoenix both take a while after their ports open.
    assert compose_text().count("healthcheck:") >= 2


def services() -> dict:
    return yaml.safe_load(compose_text())["services"]


def test_every_published_port_is_bound_to_the_loopback() -> None:
    for name, service in services().items():
        for port in service.get("ports", []):
            assert str(port).startswith("127.0.0.1:"), (name, port)


def test_a_service_on_the_host_network_is_told_to_bind_the_loopback() -> None:
    # On the host network a service binds every interface unless told
    # otherwise, and WSL's mirrored networking puts those on the LAN.
    on_host = {
        name: service
        for name, service in services().items()
        if service.get("network_mode") == "host"
    }
    assert set(on_host) == {"maildev"}
    command = on_host["maildev"]["command"]
    assert command[command.index("--ip") + 1] == "127.0.0.1"
    assert command[command.index("--web-ip") + 1] == "127.0.0.1"
    assert "ports" not in on_host["maildev"]


def test_phoenix_is_not_on_the_host_network() -> None:
    # Its gRPC port binds every interface whatever PHOENIX_HOST says.
    assert services()["phoenix"].get("network_mode") != "host"
