"""The official days do not depend on the language of the machine."""

from datetime import date

import pytest

from src.approval import holidays
from src.approval.schedule import ScheduleError


@pytest.mark.parametrize("language", ["en_US.UTF-8", "tr_TR.UTF-8"])
def test_turkey_ignores_system_language(monkeypatch, language):
    """An English machine still gets the Turkish names and the eves.

    The package follows the system's language when none is named; the
    religious holidays are found by their Turkish names, so an English
    machine could not start the API (min() of nothing).
    """
    monkeypatch.delenv("LC_ALL", raising=False)
    monkeypatch.setenv("LANG", language)
    days = holidays.official("TR", (2026, 2027))
    assert any("Ramazan Bayramı" in d.name for d in days)
    assert any(d.kind == "short" for d in days)


def test_other_country_uses_own_language(monkeypatch):
    """Another country's names come in its own language, not the system's."""
    monkeypatch.delenv("LC_ALL", raising=False)
    monkeypatch.setenv("LANG", "en_US.UTF-8")
    days = holidays.official("DE", (2026,))
    assert any("Neujahr" in d.name for d in days)


def test_every_country_gives_its_official_days():
    """No country of the package fails: some names pass 60 characters.

    A day that is two holidays is one name joined with "; ", and a few
    names are long on their own. The limit of a typed name does not hold
    for them.
    """
    failed = {}
    for code in sorted(holidays.countries()):
        try:
            holidays.official(code, holidays.years_from(date(2026, 12, 10)))
        except ScheduleError as error:
            failed[code] = str(error)
    assert failed == {}
