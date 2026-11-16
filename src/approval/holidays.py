"""The official holidays and half days of a country, by year.

Written to the store at every start of the API
(`ScheduleStore.sync_official`) as official days: nobody changes or removes
them in the interface (decided 2026-11-12), while a person adds days of
their own (a bridge day, a company holiday) beside them.

Every date and name comes from the `holidays` package (offline, its
version pinned in the lock file): it is the one source, so a later year
needs no list written by hand and no other source is read here. The
package's own tables of the religious holidays say they follow Diyanet; we
did not read Diyanet's page ourselves (it did not answer on 2026-11-16), so
a date is as right as the package. The package is updated once a year.

What the package does not give, and this file adds for Turkey only:
- The half days: the eve (arife) of the first day of a religious holiday
  and 28 October, the day before Cumhuriyet Bayramı, end at 13:00 (Law
  2429, art. 1 and 2, as amended).
- A government decision to join a holiday to a weekend (a nine-day break):
  it is not a rule, so it is added by hand as a day of the person's own.
Other countries get their holidays and no half days.
"""

from datetime import date, time

import holidays as package

from src.approval.schedule import SpecialDay

HALF_DAY_ENDS = time(13, 0)
# The names the package gives the religious holidays; the eve of the first
# day is a half day, and so is the eve of Cumhuriyet Bayramı.
RELIGIOUS = ("Ramazan Bayramı", "Kurban Bayramı")
EVE_OF = "Cumhuriyet Bayramı"
# The years written at a start: this one and the two after it.
YEARS_AHEAD = 2


def holiday(day: date, name: str) -> SpecialDay:
    """Make an official holiday."""
    return SpecialDay(day, name, "holiday", official=True)


def half(day: date, name: str) -> SpecialDay:
    """Make a half day: the afternoon holiday starts at 13:00."""
    return SpecialDay(day, name, "short", HALF_DAY_ENDS, official=True)


def countries() -> frozenset[str]:
    """Return the two-letter codes of the countries the package knows."""
    return frozenset(
        code for code in package.list_supported_countries() if len(code) == 2
    )


def is_country(code: str) -> bool:
    """Say whether a code is a country with a list of holidays."""
    return code in countries()


def numbered(day: date, name: str, first: dict[tuple[int, str], date]) -> str:
    """Name a day of a religious holiday by its number ("... 2. gün").

    The package gives the same name to every day. A day that is also
    another holiday (19 May 2027 ends Kurban Bayramı) keeps the name of the
    other holiday: its number would hide it.
    """
    other = [part for part in name.split("; ") if part not in RELIGIOUS]
    if other:
        return "; ".join(other)
    if name not in RELIGIOUS:
        return name
    number = (day - first[(day.year, name)]).days + 1
    return f"{name} {number}. gün"


def turkey(years: tuple[int, ...]) -> tuple[SpecialDay, ...]:
    """Return the holidays and half days of Turkey for the years given.

    The holidays are the package's. A half day is added the day before
    Cumhuriyet Bayramı and before the first day of each religious holiday
    (the eve), unless that day is a holiday itself.
    """
    given: dict[date, str] = {}
    for year in years:
        given.update(package.country_holidays("TR", years=year))
    first = {
        (year, each): min(
            d for d, name in given.items() if each in name and d.year == year
        )
        for year in years
        for each in RELIGIOUS
    }
    days = [
        holiday(day, numbered(day, name, first)) for day, name in given.items()
    ]
    eves = set(first.values())
    eves |= {d for d, name in given.items() if EVE_OF in name}
    for start in eves:
        eve = date.fromordinal(start.toordinal() - 1)
        if eve not in given:
            days.append(half(eve, f"{given[start]} arifesi"))
    return tuple(sorted(days, key=lambda d: d.day))


def other(country: str, years: tuple[int, ...]) -> tuple[SpecialDay, ...]:
    """Return the holidays of another country (no half days)."""
    days: dict[date, str] = {}
    for year in years:
        days.update(package.country_holidays(country, years=year))
    return tuple(holiday(day, days[day]) for day in sorted(days))


def official(country: str, years: tuple[int, ...]) -> tuple[SpecialDay, ...]:
    """Return the official days of a country for the years given.

    Raises:
        ValueError: If the code is not a country the package knows.
    """
    if not is_country(country):
        raise ValueError(f"{country!r} is not a country with holidays")
    return turkey(years) if country == "TR" else other(country, years)


def years_from(today: date) -> tuple[int, ...]:
    """Return the years to write: the year of `today` and the next ones."""
    return tuple(range(today.year, today.year + YEARS_AHEAD + 1))
