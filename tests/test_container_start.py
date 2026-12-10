"""The start of the API in its container."""

import stat

import pytest

import config
from src import container_start


def test_parse_reads_names_and_values_and_skips_the_rest() -> None:
    text = "# a comment\n\nA=1\nB = \"two words\"\nC=\nnot a line\nD='x'\n"
    assert container_start.parse(text) == {
        "A": "1",
        "B": "two words",
        "D": "x",
    }


def test_a_variable_that_is_set_wins_over_the_file(tmp_path) -> None:
    path = tmp_path / ".env"
    path.write_text("A=file\nB=file\n", encoding="utf-8")
    environ = {"A": "compose"}
    container_start.load(path, environ)
    assert environ == {"A": "compose", "B": "file"}


def test_prepare_makes_the_settings_and_the_key(tmp_path, capsys) -> None:
    (tmp_path / ".env.example").write_text(
        "DATA_MODE=real\nIDENTITY_DB_KEY=\n", encoding="utf-8"
    )
    container_start.prepare(tmp_path)
    env = tmp_path / ".env"
    assert stat.S_IMODE(env.stat().st_mode) == 0o600
    values = container_start.parse(env.read_text(encoding="utf-8"))
    key = values[config.IDENTITY_KEY_VARIABLE]
    assert len(key) >= config.IDENTITY_KEY_MIN_LENGTH
    assert key not in capsys.readouterr().out


def test_prepare_keeps_a_key_that_is_there(tmp_path) -> None:
    (tmp_path / ".env.example").write_text("A=1\n", encoding="utf-8")
    key = "ab" * 32
    (tmp_path / ".env").write_text(
        f"{config.IDENTITY_KEY_VARIABLE}={key}\n", encoding="utf-8"
    )
    container_start.prepare(tmp_path)
    kept = container_start.parse((tmp_path / ".env").read_text("utf-8"))
    assert kept[config.IDENTITY_KEY_VARIABLE] == key


def test_the_services_are_found_by_name_only_in_the_container(
    monkeypatch,
) -> None:
    # A development `.env` may set the host network (task loads it).
    monkeypatch.delenv(config.NETWORK_VARIABLE, raising=False)
    monkeypatch.delenv(config.IN_CONTAINER_VARIABLE, raising=False)
    assert config.service_host("ollama") == "127.0.0.1"
    monkeypatch.setenv(config.IN_CONTAINER_VARIABLE, "1")
    assert config.service_host("ollama") == "ollama"
    assert config.service_host("maildev") == "citehire-maildev-1"


def test_the_host_network_finds_services_on_loopback(monkeypatch) -> None:
    """On the host network every service is on the machine's loopback."""
    monkeypatch.setenv(config.IN_CONTAINER_VARIABLE, "1")
    monkeypatch.setenv(config.NETWORK_VARIABLE, "host")
    assert config.service_host("ollama") == "127.0.0.1"
    assert config.service_host("maildev") == "127.0.0.1"


@pytest.mark.parametrize(
    ("network", "address"),
    [("host", "127.0.0.1"), (" host ", "127.0.0.1"), ("", "0.0.0.0")],
)
def test_the_api_binds_loopback_on_the_host_network(
    network: str, address: str
) -> None:
    """On the host network every address would put the API on the LAN.

    WSL's mirrored networking gives the interfaces of the machine to the
    host network, so the API listens on the loopback there.
    """
    environ = {config.NETWORK_VARIABLE: network} if network else {}
    assert container_start.bind_address(environ) == address
