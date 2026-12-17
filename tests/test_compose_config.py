import re
import shutil
import subprocess
from pathlib import Path

import pytest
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


def test_requests_are_served_one_at_a_time() -> None:
    found = re.search(r"OLLAMA_NUM_PARALLEL:\s*(\d+)", compose_text())
    assert found and int(found.group(1)) == 1


def test_the_waiting_queue_is_written_down() -> None:
    found = re.search(r"OLLAMA_MAX_QUEUE:\s*(\d+)", compose_text())
    assert found and int(found.group(1)) == 512


def test_every_service_restarts_unless_stopped() -> None:
    # The web tools container (`task web`) is a one-off run, not a service.
    for name, service in services().items():
        if name != "web":
            assert service.get("restart") == "unless-stopped", name


def test_services_with_a_slow_start_have_a_healthcheck() -> None:
    # Ollama and Phoenix both take a while after their ports open.
    assert compose_text().count("healthcheck:") >= 2


def services() -> dict:
    return yaml.safe_load(compose_text())["services"]


def test_every_published_port_is_bound_to_the_loopback() -> None:
    for name, service in services().items():
        for port in service.get("ports", []):
            assert str(port).startswith("127.0.0.1:"), (name, port)


def test_maildev_and_web_publish_on_the_loopback() -> None:
    """The default network is a bridge, so Docker Desktop passes the port.

    Both ports are published on 127.0.0.1 only, so listening on every
    address inside the container opens nothing to the machine's network.
    """
    # MailDev joins the project's network by name, the interface the
    # default bridge; both can be moved to the host network in `.env`.
    expected = {
        "maildev": "${CITEHIRE_NETWORK:-citehire_default}",
        "web": "${CITEHIRE_NETWORK:-bridge}",
    }
    for name, network in expected.items():
        service = services()[name]
        assert service["network_mode"] == network
        assert service["ports"], name
        assert all(str(p).startswith("127.0.0.1:") for p in service["ports"])


def test_the_host_network_choice_binds_the_loopback() -> None:
    """CITEHIRE_BIND is what a host network service listens on.

    On the host network a service binds every interface unless told
    otherwise, and WSL's mirrored networking puts those on the LAN, so the
    setting that chooses that network (see .env.example) names the loopback.
    """
    maildev = services()["maildev"]
    assert maildev["environment"] == {
        "CITEHIRE_NETWORK": "${CITEHIRE_NETWORK:-}",
        "CITEHIRE_BIND": "${CITEHIRE_BIND:-}",
    }
    env = services()["web"]["environment"]
    assert env["DEV_HOST"] == "${CITEHIRE_BIND:-0.0.0.0}"
    assert env["CITEHIRE_NETWORK"] == "${CITEHIRE_NETWORK:-}"
    example = (COMPOSE.parent / ".env.example").read_text(encoding="utf-8")
    assert "CITEHIRE_NETWORK=host" in example
    assert "CITEHIRE_BIND=127.0.0.1" in example


def maildev_address(tmp_path: Path, environ: dict[str, str]) -> list[str]:
    """Run MailDev's entry point with a stand-in and return its arguments."""
    script = services()["maildev"]["entrypoint"][-1].replace("$$", "$")
    stand_in = tmp_path / "bin" / "maildev"
    stand_in.parent.mkdir(exist_ok=True)
    stand_in.write_text('#!/bin/sh\necho "$@"\n')
    stand_in.chmod(0o755)
    done = subprocess.run(
        ["sh", "-c", script],
        cwd=tmp_path,
        env={"PATH": "/usr/bin:/bin", **environ},
        capture_output=True,
        text=True,
        check=True,
    )
    return done.stdout.split()


@pytest.mark.skipif(shutil.which("sh") is None, reason="needs a POSIX shell")
@pytest.mark.parametrize(
    ("environ", "address"),
    [
        ({"CITEHIRE_NETWORK": "host", "CITEHIRE_BIND": ""}, "127.0.0.1"),
        (
            {"CITEHIRE_NETWORK": "host", "CITEHIRE_BIND": "0.0.0.0"},
            "127.0.0.1",
        ),
        ({"CITEHIRE_NETWORK": "", "CITEHIRE_BIND": ""}, "0.0.0.0"),
        ({"CITEHIRE_NETWORK": "", "CITEHIRE_BIND": "127.0.0.1"}, "127.0.0.1"),
    ],
)
def test_maildev_is_on_loopback_on_the_host_network(
    tmp_path: Path, environ: dict[str, str], address: str
) -> None:
    """On the host network MailDev listens on the loopback only.

    Its own network keeps every address, which Docker needs to pass the
    port on (published on the loopback only).
    """
    assert maildev_address(tmp_path, environ) == [
        "--ip",
        address,
        "--web-ip",
        address,
    ]


def test_maildev_checks_the_loopback_address() -> None:
    """The image's own check asks for localhost, which is the IPv6 one."""
    check = services()["maildev"]["healthcheck"]["test"][-1]
    assert "http://127.0.0.1:1080/healthz" in check


def test_phoenix_is_not_on_the_host_network() -> None:
    # Its gRPC port binds every interface whatever PHOENIX_HOST says.
    assert services()["phoenix"].get("network_mode") != "host"


def test_the_web_container_is_a_profile_on_the_loopback() -> None:
    # `task up` must not start it, and Vite on the host network binds every
    # interface unless the config says otherwise.
    web = services()["web"]
    assert web["profiles"] == ["web", "app"]
    assert web["image"].startswith("node:") and "latest" not in web["image"]
    # The API key must not sit in the container for every command (npm
    # install runs package scripts there): only `task web` passes it, to the
    # dev server alone. The name of the API's own token file is no key, and
    # the file is mounted read only.
    names = [k for k in web.get("environment", {}) if "TOKEN" in k]
    assert names == ["DEV_API_TOKEN_FILE"]
    assert "./data:/data:ro" in web["volumes"]
    config_text = (COMPOSE.parent / "web" / "vite.config.ts").read_text()
    for section in ("server", "preview"):
        block = config_text.split(f"{section}: {{", 1)[1].split("}", 1)[0]
        # The server's address is chosen in web/dev-host.ts (its own test).
        host = "devHost()" if section == "server" else "'127.0.0.1'"
        assert f"host: {host}" in block and "strictPort: true" in block
        assert "port: 5173" in block


def test_the_api_allows_the_origin_the_dev_server_runs_on() -> None:
    assert "http://127.0.0.1:5173" in config.API_ALLOWED_ORIGINS


JITSI = ("jitsi-web", "jitsi-prosody", "jitsi-jicofo", "jitsi-jvb")


def jitsi_environment(name: str) -> dict:
    return {k: str(v) for k, v in services()[name]["environment"].items()}


def test_the_jitsi_servers_are_a_profile_of_pinned_images() -> None:
    # `task up` must not start four more containers, and the image version
    # is the one the settings below were measured on.
    assert set(JITSI) <= set(services())
    for name in JITSI:
        service = services()[name]
        assert service["profiles"] == ["jitsi"], name
        tag = service["image"].split("@")[0]
        assert tag.endswith(f":{config.JITSI_VERSION}"), name


def test_the_jitsi_secrets_are_not_in_the_compose_file() -> None:
    for name in JITSI:
        service = services()[name]
        assert service["env_file"] == ".env.jitsi", name
        for key in service.get("environment", {}):
            assert "SECRET" not in key and "PASSWORD" not in key, (name, key)
    ignored = (COMPOSE.parent / ".gitignore").read_text().splitlines()
    assert ".env.jitsi" in ignored


def test_a_token_decides_who_is_moderator() -> None:
    # Measured on 2026-11-14: without every one of these a person with a
    # token that says "participant" was still moderator, or a person with no
    # token could join.
    prosody = jitsi_environment("jitsi-prosody")
    assert prosody["AUTH_TYPE"] == "jwt" and prosody["ENABLE_AUTH"] == "1"
    assert prosody["ENABLE_GUESTS"] == "0"
    assert prosody["XMPP_MUC_MODULES"] == "token_affiliation"
    jicofo = jitsi_environment("jitsi-jicofo")
    assert jicofo["ENABLE_AUTO_OWNER"] == "0"
    assert jicofo["JICOFO_ENABLE_AUTH"] == "0"
    assert jicofo["ENABLE_MODERATOR_CHECKS"] == "1"


def test_the_server_accepts_only_the_tokens_the_api_makes() -> None:
    prosody = jitsi_environment("jitsi-prosody")
    assert prosody["JWT_ACCEPTED_ISSUERS"] == config.MEETING_JWT_ISSUER
    assert prosody["JWT_APP_ID"] == config.MEETING_JWT_ISSUER
    assert prosody["JWT_ACCEPTED_AUDIENCES"] == config.MEETING_JWT_AUDIENCE


def test_the_jitsi_page_is_https_on_the_loopback() -> None:
    web = services()["jitsi-web"]
    assert web["ports"] == ["127.0.0.1:8443:8443"]
    assert jitsi_environment("jitsi-web")["DISABLE_HTTPS"] == "0"


def test_the_api_service_is_a_profile_on_the_loopback() -> None:
    """`docker compose --profile app up` starts the API with the rest.

    `task up` must not start it (the API runs on the machine there), and the
    page calls it on the loopback (config.API_ALLOWED_ORIGINS).
    """
    api = services()["api"]
    assert api["profiles"] == ["app"]
    assert api["network_mode"] == "${CITEHIRE_NETWORK:-citehire_default}"
    assert api["environment"]["CITEHIRE_NETWORK"] == "${CITEHIRE_NETWORK:-}"
    assert api["ports"] == ["127.0.0.1:8000:8000"]
    assert api["environment"]["CITEHIRE_IN_CONTAINER"] == "1"
    assert api["command"] == ["python", "-m", "src.container_start"]
    assert "./:/app" in api["volumes"]


def test_the_api_container_holds_no_secret() -> None:
    """The keys are read from the clone's `.env`, never set by Compose."""
    environment = services()["api"]["environment"]
    for name in environment:
        assert not any(
            word in name for word in ("KEY", "TOKEN", "PASSWORD", "SECRET")
        ), name


def test_the_api_image_is_pinned_by_tag_and_digest() -> None:
    dockerfile = (COMPOSE.parent / "docker" / "api.Dockerfile").read_text()
    base = re.search(r"^FROM\s+(\S+)", dockerfile, re.MULTILINE)
    assert base and re.search(r":[\w.\-]+@sha256:[0-9a-f]{64}$", base.group(1))
    assert "latest" not in base.group(1)


def test_the_build_context_holds_only_the_packages() -> None:
    """The folder of the clone has the databases; none may enter a build."""
    ignore = (COMPOSE.parent / ".dockerignore").read_text().splitlines()
    rules = [line for line in ignore if line and not line.startswith("#")]
    assert rules[0] == "*"
    assert set(rules[1:]) == {
        "!pyproject.toml",
        "!uv.lock",
        "!.python-version",
    }


def test_the_names_the_api_uses_are_the_ones_compose_gives() -> None:
    """Inside the container MailDev is found by its container name.

    It joins the project's network by `network_mode`, which gives it no
    alias of its service name: Compose names its container
    `<project>-<service>-1` and the network `<project>_default`.
    """
    compose = yaml.safe_load(compose_text())
    project = compose["name"]
    assert "container_name" not in compose["services"]["maildev"]
    assert config.CONTAINER_NAMES["maildev"] == f"{project}-maildev-1"
    default = compose["services"]["maildev"]["network_mode"]
    assert default == "${CITEHIRE_NETWORK:-" + f"{project}_default" + "}"
