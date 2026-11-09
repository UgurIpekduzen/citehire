from pathlib import Path

import pytest

import config

ROOT = Path(__file__).resolve().parent.parent


@pytest.fixture(autouse=True)
def clean_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    """Start every test without a DATA_MODE or a kill switch."""
    monkeypatch.delenv("DATA_MODE", raising=False)
    monkeypatch.delenv(config.CLOUD_PAUSED_VARIABLE, raising=False)


def test_unset_mode_is_real() -> None:
    assert config.data_mode() == "real"


def test_blank_mode_is_real(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DATA_MODE", "  ")
    assert config.data_mode() == "real"


def test_mode_is_case_insensitive(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DATA_MODE", "Demo")
    assert config.data_mode() == "demo"


def test_unknown_mode_stops_the_program(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("DATA_MODE", "production")
    with pytest.raises(config.ConfigError):
        config.data_mode()
    with pytest.raises(config.ConfigError):
        config.cloud_allowed()


def test_cloud_is_closed_when_nothing_is_set() -> None:
    assert config.cloud_allowed() is False


def test_cloud_is_closed_in_real_mode(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("DATA_MODE", "real")
    assert config.cloud_allowed() is False


def test_demo_mode_allows_the_cloud(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DATA_MODE", "demo")
    assert config.cloud_allowed() is True


@pytest.mark.parametrize("value", ["1", "true", "YES"])
def test_kill_switch_closes_the_cloud_in_demo_mode(
    monkeypatch: pytest.MonkeyPatch, value: str
) -> None:
    monkeypatch.setenv("DATA_MODE", "demo")
    monkeypatch.setenv(config.CLOUD_PAUSED_VARIABLE, value)
    assert config.cloud_allowed() is False


def test_application_code_does_not_name_the_paid_keys() -> None:
    offenders = [
        f"{path.relative_to(ROOT)}: {name}"
        for path in sorted((ROOT / "src").rglob("*.py"))
        for name in config.EVAL_KEY_VARIABLES
        if name in path.read_text(encoding="utf-8")
    ]
    assert not offenders, f"paid keys named in src/: {offenders}"


def test_env_example_holds_no_secret() -> None:
    values = {}
    for line in (ROOT / ".env.example").read_text().splitlines():
        if "=" in line and not line.lstrip().startswith("#"):
            name, _, value = line.partition("=")
            values[name.strip()] = value.strip()
    assert values["DATA_MODE"] == "real"
    for name in config.EVAL_KEY_VARIABLES:
        assert values[name] == ""
