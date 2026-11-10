import re
from pathlib import Path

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
