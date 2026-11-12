"""Settings every test starts from.

The interview hours and the zone come from the environment (config.py); a
test must not depend on the clock of the machine or on a value in .env, so
each one starts in UTC with the default working day.
"""

import pytest

import config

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
