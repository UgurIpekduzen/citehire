"""Tests for starting the interface's container."""

from pathlib import Path

import config
from src import web_run


def test_the_token_of_the_settings_wins(tmp_path: Path) -> None:
    """The file the API made is the fallback."""
    kept = tmp_path / "api-token"
    kept.write_text("from-file\n", encoding="utf-8")
    environ = {config.API_TOKEN_VARIABLE: "from-env"}
    assert web_run.token_of(environ, kept) == "from-env"
    assert web_run.token_of({}, kept) == "from-file"


def test_no_token_anywhere_gives_an_empty_one(tmp_path: Path) -> None:
    """The container still starts; the page then asks for the link."""
    assert web_run.token_of({}, tmp_path / "missing") == ""


def test_the_code_is_passed_only_when_there_is_one() -> None:
    """A run with no browser carries no sign-in code."""
    without = web_run.command({}, demo=False)
    with_code = web_run.command({"DEV_SIGNIN_CODE": "c"}, demo=False)
    assert "DEV_SIGNIN_CODE" not in without[:-1]
    assert "DEV_SIGNIN_CODE" in with_code


def test_the_demo_points_the_interface_at_the_demo_api() -> None:
    """The demo run sets the address of the second API."""
    demo = web_run.command({}, demo=True)
    assert f"VITE_API_URL={web_run.DEMO_API_URL}" in demo
    assert not any(
        "VITE_API_URL" in word for word in web_run.command({}, False)
    )


def test_the_command_runs_the_web_profile_without_dependencies() -> None:
    """The container is the web service alone, removed when it ends."""
    words = web_run.command({}, demo=False)
    assert words[:6] == [
        "docker",
        "compose",
        "--profile",
        "web",
        "run",
        "--rm",
    ]
    assert "--no-deps" in words
    # Without it a published port stays closed under `run`.
    assert "--service-ports" in words


def test_the_browser_is_given_no_secret() -> None:
    """The program that opens the browser has none of the keys."""
    environ = {
        config.IDENTITY_KEY_VARIABLE: "k",
        config.API_TOKEN_VARIABLE: "t",
        config.EVAL_KEY_VARIABLES[0]: "e",
        "PATH": "/bin",
        "DEV_SIGNIN_CODE": "c",
    }
    assert web_run.browser_environment(environ) == {
        "PATH": "/bin",
        "DEV_SIGNIN_CODE": "c",
    }
