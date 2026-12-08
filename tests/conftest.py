"""Settings every test starts from.

The interview hours and the zone come from the environment (config.py); a
test must not depend on the clock of the machine or on a value in .env, so
each one starts in UTC with the default working day. The same goes for the
meeting server and the outside address of the API: with them set in .env
online meetings would be on in every test, so a test that needs them sets
them itself.
"""

import pytest

import config
from eval import progress

VARIABLES = (
    config.WORK_START_VARIABLE,
    config.WORK_END_VARIABLE,
    config.LUNCH_START_VARIABLE,
    config.LUNCH_END_VARIABLE,
)


@pytest.fixture(autouse=True)
def fixed_interview_hours(monkeypatch: pytest.MonkeyPatch) -> None:
    """Pin the zone to UTC and the working day to the defaults."""
    monkeypatch.setenv(config.TIMEZONE_VARIABLE, "UTC")
    for variable in VARIABLES:
        monkeypatch.delenv(variable, raising=False)


@pytest.fixture(autouse=True)
def no_meeting_server(monkeypatch: pytest.MonkeyPatch) -> None:
    """Start with online meetings off and no outside address."""
    monkeypatch.delenv(config.MEETING_SERVER_VARIABLE, raising=False)
    monkeypatch.delenv(config.PUBLIC_URL_VARIABLE, raising=False)


@pytest.fixture(autouse=True)
def text_route_on(monkeypatch: pytest.MonkeyPatch) -> None:
    """Mount `POST /cvs`: the tests add CVs as text, not as images."""
    monkeypatch.setenv(config.TEXT_CVS_VARIABLE, "1")


@pytest.fixture(autouse=True)
def no_cloud_key(
    monkeypatch: pytest.MonkeyPatch, tmp_path_factory: pytest.TempPathFactory
) -> None:
    """Keep a test of the real app away from the person's cloud setting."""
    path = tmp_path_factory.mktemp("cloud") / "cloud-reading.json"
    monkeypatch.setattr(config, "CLOUD_READING_PATH", path)


@pytest.fixture(autouse=True)
def no_progress_board(
    monkeypatch: pytest.MonkeyPatch, tmp_path_factory: pytest.TempPathFactory
) -> None:
    """Keep the lines of tested runs out of the view of real ones."""
    monkeypatch.setattr(progress, "BOARD", tmp_path_factory.mktemp("board"))


@pytest.fixture(autouse=True)
def no_tagger_choice(
    monkeypatch: pytest.MonkeyPatch, tmp_path_factory: pytest.TempPathFactory
) -> None:
    """Start with the name tagger off, whatever the person chose or set."""
    path = tmp_path_factory.mktemp("tagger") / "tagger.json"
    monkeypatch.setattr(config, "TAGGER_SETTINGS_PATH", path)
    monkeypatch.delenv(config.TAGGER_VARIABLE, raising=False)
