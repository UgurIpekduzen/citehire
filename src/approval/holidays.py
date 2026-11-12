"""The starting list of Turkish public holidays and half days.

Written to the store at every start of the API (`ScheduleStore.sync_official`)
as official days: nobody changes or removes them in the interface (the
owner's decision of 2026-11-12), while a person adds days of their own (a
bridge day, a company holiday) beside them. It holds 2026 and 2027 only: the
dates of the religious holidays change every year and are not computed here,
so a later year is added to this file.

Sources, read on 2026-11-12:
- Law 2429 (Ulusal Bayram ve Genel Tatiller Hakkında Kanun) art. 1 and 2, as
  amended: 29 October, 23 April, 19 May, 30 August, 1 January, 1 May and
  15 July (art. 2/C, Law 6752) are holidays; the Republic Day holiday starts
  at 13:00 on 28 October; Ramazan Bayramı is 3.5 days and Kurban Bayramı 4.5
  days, both counted from 13:00 on the day before (the arife). Read from the
  Word copy on mevzuat.gov.tr, whose characters were garbled; the
  wording was rebuilt by hand, the numbers and hours were not in doubt.
- The dates of the religious holidays: 2026 from Diyanet's own sermon
  notices (20 March and 27 May 2026) and from news pages that quote the
  Diyanet calendar; 2027 only from news pages that quote it (Ramazan
  Bayramı 9-11 March, Kurban Bayramı 16-19 May). Diyanet's own calendar
  page could not be read, so the 2027 dates are not checked against the
  source itself.
- Not covered: a government decision to join a holiday to a weekend (a
  nine-day break). None was found for 2026 or 2027; one is added by hand
  as a day of the person's own.
"""

from datetime import date, time

from src.approval.schedule import SpecialDay

HALF_DAY_ENDS = time(13, 0)


def holiday(day: date, name: str) -> SpecialDay:
    """Make an official holiday."""
    return SpecialDay(day, name, "holiday", official=True)


def half(day: date, name: str) -> SpecialDay:
    """Make a half day: the afternoon holiday starts at 13:00."""
    return SpecialDay(day, name, "short", HALF_DAY_ENDS, official=True)


def fixed(year: int) -> list[SpecialDay]:
    """The holidays that fall on the same date every year."""
    return [
        holiday(date(year, 1, 1), "Yılbaşı"),
        holiday(date(year, 4, 23), "Ulusal Egemenlik ve Çocuk Bayramı"),
        holiday(date(year, 5, 1), "Emek ve Dayanışma Günü"),
        holiday(date(year, 5, 19), "Atatürk'ü Anma, Gençlik ve Spor Bayramı"),
        holiday(date(year, 7, 15), "Demokrasi ve Milli Birlik Günü"),
        holiday(date(year, 8, 30), "Zafer Bayramı"),
        half(date(year, 10, 28), "Cumhuriyet Bayramı arifesi"),
        holiday(date(year, 10, 29), "Cumhuriyet Bayramı"),
    ]


def religious(
    arife: date, days: int, name: str, taken: set[date]
) -> list[SpecialDay]:
    """The eve (a half day) and the days of a religious holiday.

    A day that is already a holiday (19 May 2027 is the last day of Kurban
    Bayramı) is skipped here; the fixed list names it.
    """
    out = [half(arife, f"{name} arifesi")]
    for number in range(1, days + 1):
        day = date.fromordinal(arife.toordinal() + number)
        if day not in taken:
            out.append(holiday(day, f"{name} {number}. gün"))
    return out


def turkey() -> tuple[SpecialDay, ...]:
    """Return the holidays and half days of 2026 and 2027, earliest first."""
    days = fixed(2026) + fixed(2027)
    taken = {d.day for d in days}
    days += religious(date(2026, 3, 19), 3, "Ramazan Bayramı", taken)
    days += religious(date(2026, 5, 26), 4, "Kurban Bayramı", taken)
    days += religious(date(2027, 3, 8), 3, "Ramazan Bayramı", taken)
    days += religious(date(2027, 5, 15), 4, "Kurban Bayramı", taken)
    return tuple(sorted(days, key=lambda d: d.day))
