"""The days and hours an interview may be planned in, and how a time is shown.

A meeting must fall on a working day, fit inside the working day and not
touch the lunch break. Special days change that for one date: a holiday has
no meetings at all, a short day ends earlier (a half day, like the eve of a
religious holiday). The times are wall-clock times of one zone
(config.local_zone, the machine's own when none is set); the approval
service keeps every moment in UTC and this module turns it back to the wall
clock to check it and to write it in an e-mail.

It does not know the holidays of any country: the list of special days is
kept by `ScheduleStore` and filled by a person (or by the starting list in
src/approval/holidays.py).
"""

from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta, tzinfo
from zoneinfo import ZoneInfo

import config
from src.identity.store import IdentityStore

# ISO weekdays, Monday is 1 and Sunday is 7: the usual office week.
DEFAULT_WORK_DAYS = (1, 2, 3, 4, 5)
# The country whose holidays count until one is chosen.
DEFAULT_COUNTRY = "TR"
KINDS = ("holiday", "short")
MAX_NAME = 60
# A name the `holidays` package gives is not typed by a person: 43 of its
# 251 countries have a name past 60 characters (a day that is two holidays
# is one name joined with "; ", the longest 164 characters on 2026-12-10).
# Room is left over that for a later year.
MAX_OFFICIAL_NAME = 300

# The names of months and weekdays an e-mail writes a day with, in its own
# language. Written out, not taken from the machine's locale: the server's
# locale is not the language of the e-mail, and "2026-12-07" read as a code
# next to the interface's "7 Aralık Pazartesi".
MONTHS = {
    "en": (
        "January",
        "February",
        "March",
        "April",
        "May",
        "June",
        "July",
        "August",
        "September",
        "October",
        "November",
        "December",
    ),
    "tr": (
        "Ocak",
        "Şubat",
        "Mart",
        "Nisan",
        "Mayıs",
        "Haziran",
        "Temmuz",
        "Ağustos",
        "Eylül",
        "Ekim",
        "Kasım",
        "Aralık",
    ),
}
WEEKDAYS = {
    "en": (
        "Monday",
        "Tuesday",
        "Wednesday",
        "Thursday",
        "Friday",
        "Saturday",
        "Sunday",
    ),
    "tr": (
        "Pazartesi",
        "Salı",
        "Çarşamba",
        "Perşembe",
        "Cuma",
        "Cumartesi",
        "Pazar",
    ),
}


class ScheduleError(ValueError):
    """The hours or days do not make a working week."""


def clock_text(moment: time) -> str:
    """Write a wall-clock time as HH:MM."""
    return moment.strftime("%H:%M")


def offset_text(moment: datetime) -> str:
    """Write the offset of an aware moment from UTC as UTC+03:00."""
    offset = moment.utcoffset() or timedelta(0)
    minutes = int(offset.total_seconds() // 60)
    sign = "+" if minutes >= 0 else "-"
    hours, rest = divmod(abs(minutes), 60)
    return f"UTC{sign}{hours:02d}:{rest:02d}"


@dataclass(frozen=True)
class SpecialDay:
    """A date that is not an ordinary working day.

    `kind` "holiday" has no meetings; "short" is a working day that ends at
    `ends_at` (the lunch break still applies when it is before that time).
    """

    day: date
    name: str
    kind: str
    ends_at: time | None = None
    # An official holiday or half day (from the law and the religious
    # calendar): it is locked, nobody changes or removes it in the
    # interface. The days a person adds are not official.
    official: bool = False
    # The English name of an official day ("" when there is none: the
    # screens then show `name`). A day a person adds has one name only.
    name_en: str = ""

    def __post_init__(self) -> None:
        """Refuse a day that says nothing or says it twice."""
        if not self.name.strip():
            raise ScheduleError("a special day needs a name")
        longest = MAX_OFFICIAL_NAME if self.official else MAX_NAME
        if len(self.name) > longest:
            raise ScheduleError(f"name is longer than {longest} characters")
        if self.kind not in KINDS:
            raise ScheduleError("a special day is a holiday or a short day")
        if self.kind == "short" and self.ends_at is None:
            raise ScheduleError("a short day needs an end time")
        if self.kind == "holiday" and self.ends_at is not None:
            raise ScheduleError("a holiday has no end time")


@dataclass(frozen=True)
class Schedule:
    """The working week, the working day, the lunch break and the zone."""

    work_start: time
    work_end: time
    lunch_start: time
    lunch_end: time
    # None means the clock of the machine the API runs on.
    zone: tzinfo | None = None
    work_days: tuple[int, ...] = DEFAULT_WORK_DAYS
    special_days: tuple[SpecialDay, ...] = ()

    def __post_init__(self) -> None:
        """Refuse hours and days that make no working week."""
        if not self.work_start < self.work_end:
            raise ScheduleError("the working day must end after it starts")
        if not (
            self.work_start
            <= self.lunch_start
            < self.lunch_end
            <= self.work_end
        ):
            raise ScheduleError(
                "the lunch break must be inside the working day"
            )
        if not self.work_days:
            raise ScheduleError("at least one working day is needed")

    @classmethod
    def from_config(cls) -> "Schedule":
        """Read the hours and the zone from the environment (config.py).

        The working days are the default week and there are no special
        days: those are kept in the identity store, not in the environment.

        Raises:
            ConfigError: If a setting is wrong (see config.py).
        """
        try:
            return cls(*config.interview_hours(), zone=config.local_zone())
        except ScheduleError as error:
            raise config.ConfigError(str(error)) from None

    @property
    def zone_name(self) -> str:
        """The zone's name (Europe/Istanbul), or "" for the machine's."""
        if self.zone is None:
            return ""
        return getattr(self.zone, "key", None) or self.zone.tzname(None) or ""

    def local(self, moment: datetime) -> datetime:
        """Return a moment as the schedule's zone shows it on the wall."""
        return moment.astimezone(self.zone)

    def now_offset(self) -> str:
        """Return today's offset of the zone from UTC, as UTC+03:00."""
        return offset_text(self.local(datetime.now(UTC)))

    def when_text(self, moment: datetime, language: str = "en") -> str:
        """Write a moment for an e-mail in its language, with the offset.

        "Monday, 7 December 2026, 15:45 (UTC+03:00)" and "7 Aralık 2026
        Pazartesi, 15:45 (UTC+03:00)": the day before the month in both,
        so an English reader outside the United States does not read
        7 December as 12 July; the clock is 24-hour, as on the screens.
        """
        local = self.local(moment)
        month = MONTHS[language][local.month - 1]
        weekday = WEEKDAYS[language][local.weekday()]
        clock = f"{local:%H:%M} ({offset_text(local)})"
        if language == "tr":
            return f"{local.day} {month} {local.year} {weekday}, {clock}"
        return f"{weekday}, {local.day} {month} {local.year}, {clock}"

    def special(self, day: date) -> SpecialDay | None:
        """Return the special day of a date, or None for an ordinary one."""
        return next((s for s in self.special_days if s.day == day), None)

    def problem(self, starts_at: datetime, minutes: int) -> str | None:
        """Say why a meeting does not fit, or None when it does.

        Args:
            starts_at: The start, a timezone-aware moment.
            minutes: The length of the meeting.
        """
        start = self.local(starts_at)
        end = start + timedelta(minutes=minutes)
        began, ended = start.time(), end.time()
        special = self.special(start.date())
        if special and special.kind == "holiday":
            return f"the meeting falls on a holiday ({special.name})"
        if start.isoweekday() not in self.work_days:
            return "the meeting falls on a day off"
        closing = self.work_end
        if special and special.ends_at is not None:
            closing = min(closing, special.ends_at)
        if end.date() != start.date() or began < self.work_start:
            return self._outside()
        if ended > closing:
            if special and closing == special.ends_at:
                return (
                    f"the meeting must end by {clock_text(closing)} "
                    f"on a short day ({special.name})"
                )
            return self._outside()
        if began < self.lunch_end and ended > self.lunch_start:
            return (
                "the meeting overlaps the lunch break "
                f"({clock_text(self.lunch_start)}-"
                f"{clock_text(self.lunch_end)})"
            )
        return None

    def _outside(self) -> str:
        """Return the refusal for a meeting outside the working day."""
        return (
            "the meeting must be within working hours "
            f"({clock_text(self.work_start)}-{clock_text(self.work_end)})"
        )


class ScheduleStore:
    """Keeps what a person set in the interface, in the identity store.

    Two tables: `schedule_setting` (the four hours, the zone, the working
    days; a key that is missing counts as not set) and `special_day` (one
    row per date; the official ones are locked). Until something is stored
    the environment's values and the defaults count. A stored zone of ""
    means the clock of the machine the API runs on, chosen on purpose; with
    no zone row the environment's zone counts (config.local_zone).
    """

    KEYS = ("work_start", "work_end", "lunch_start", "lunch_end")

    def __init__(self, store: IdentityStore) -> None:
        """Create the tables if they are new."""
        self.store = store
        with store.lock:
            store.connection.execute(
                "CREATE TABLE IF NOT EXISTS schedule_setting "
                "(key TEXT PRIMARY KEY, value TEXT)"
            )
            store.connection.execute(
                "CREATE TABLE IF NOT EXISTS special_day (day TEXT PRIMARY "
                "KEY, name TEXT, kind TEXT, ends_at TEXT, "
                "official INTEGER NOT NULL DEFAULT 0, "
                "name_en TEXT NOT NULL DEFAULT '')"
            )
            # A table made before the official mark existed has no column.
            columns = {
                row[1]
                for row in store.connection.execute(
                    "PRAGMA table_info(special_day)"
                )
            }
            if "official" not in columns:
                store.connection.execute(
                    "ALTER TABLE special_day ADD COLUMN official "
                    "INTEGER NOT NULL DEFAULT 0"
                )
            if "name_en" not in columns:
                store.connection.execute(
                    "ALTER TABLE special_day ADD COLUMN name_en "
                    "TEXT NOT NULL DEFAULT ''"
                )
            store.connection.commit()

    def settings(self) -> dict[str, str]:
        """Return the stored settings as they are."""
        with self.store.lock:
            return dict(
                self.store.connection.execute(
                    "SELECT key, value FROM schedule_setting"
                ).fetchall()
            )

    def days(self) -> tuple[SpecialDay, ...]:
        """Return the special days, earliest first."""
        with self.store.lock:
            rows = self.store.connection.execute(
                "SELECT day, name, kind, ends_at, official, name_en "
                "FROM special_day ORDER BY day"
            ).fetchall()
        return tuple(
            SpecialDay(
                date.fromisoformat(day),
                name,
                kind,
                time.fromisoformat(ends) if ends else None,
                bool(official),
                name_en,
            )
            for day, name, kind, ends, official, name_en in rows
        )

    def load(self) -> Schedule:
        """Return the schedule: what was set, else the environment's.

        Raises:
            ConfigError: If a setting of the environment is wrong.
        """
        rows = self.settings()
        base = Schedule.from_config()
        if all(key in rows for key in self.KEYS):
            hours = [time.fromisoformat(rows[key]) for key in self.KEYS]
        else:
            hours = [
                base.work_start,
                base.work_end,
                base.lunch_start,
                base.lunch_end,
            ]
        zone = base.zone
        if "timezone" in rows:
            zone = ZoneInfo(rows["timezone"]) if rows["timezone"] else None
        work_days = (
            tuple(int(d) for d in rows["work_days"].split(",") if d)
            if "work_days" in rows
            else DEFAULT_WORK_DAYS
        )
        return Schedule(
            *hours, zone=zone, work_days=work_days, special_days=self.days()
        )

    def save(self, schedule: Schedule) -> None:
        """Keep the hours, the zone and the working days of a schedule."""
        rows = [
            (key, clock_text(value))
            for key, value in zip(
                self.KEYS,
                (
                    schedule.work_start,
                    schedule.work_end,
                    schedule.lunch_start,
                    schedule.lunch_end,
                ),
                strict=True,
            )
        ] + [
            ("timezone", schedule.zone_name),
            ("work_days", ",".join(str(d) for d in schedule.work_days)),
        ]
        self._put(rows)

    def _put(self, rows: list[tuple[str, str]]) -> None:
        """Write setting rows, replacing the ones with the same key."""
        with self.store.lock:
            for key, value in rows:
                self.store.connection.execute(
                    "INSERT INTO schedule_setting (key, value) VALUES (?, ?) "
                    "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
                    (key, value),
                )
            self.store.connection.commit()

    def put_day(self, day: SpecialDay) -> None:
        """Add a special day, replacing the one of the same date.

        Raises:
            ScheduleError: If the date holds an official day: that one is
                locked (see `sync_official` for the way it is written).
        """
        if self.is_official(day.day):
            raise ScheduleError("an official holiday cannot be changed")
        self._write_day(day)

    def _write_day(self, day: SpecialDay) -> None:
        """Write one special day as it is, replacing the same date."""
        with self.store.lock:
            self.store.connection.execute(
                "INSERT INTO special_day (day, name, kind, ends_at, "
                "official, name_en) VALUES (?, ?, ?, ?, ?, ?) "
                "ON CONFLICT(day) DO UPDATE SET name = excluded.name, "
                "kind = excluded.kind, "
                "ends_at = excluded.ends_at, official = excluded.official, "
                "name_en = excluded.name_en",
                (
                    day.day.isoformat(),
                    day.name.strip(),
                    day.kind,
                    clock_text(day.ends_at) if day.ends_at else None,
                    int(day.official),
                    day.name_en.strip(),
                ),
            )
            self.store.connection.commit()

    def is_official(self, day: date) -> bool:
        """Say whether the date holds an official (locked) special day."""
        with self.store.lock:
            row = self.store.connection.execute(
                "SELECT official FROM special_day WHERE day = ?",
                (day.isoformat(),),
            ).fetchone()
        return bool(row and row[0])

    def remove_day(self, day: date) -> bool:
        """Remove the special day of a date; say whether there was one.

        Raises:
            ScheduleError: If the day is an official one.
        """
        if self.is_official(day):
            raise ScheduleError("an official holiday cannot be changed")
        with self.store.lock:
            cursor = self.store.connection.execute(
                "DELETE FROM special_day WHERE day = ?", (day.isoformat(),)
            )
            self.store.connection.commit()
            return cursor.rowcount > 0

    def country(self) -> str:
        """Return the country whose holidays count (TR until one is set)."""
        return self.settings().get("country", DEFAULT_COUNTRY)

    def set_country(self, code: str) -> None:
        """Keep the country whose holidays count."""
        self._put([("country", code)])

    def sync_official(self, days: tuple[SpecialDay, ...]) -> None:
        """Write the official days, at every start of the API.

        An official day is written as the list gives it, over whatever the
        date held (a day added by a person on a date that is later made
        official gives way). A day a person added on another date stays.
        Writing the list at every start means a year added to the list in
        a later version arrives by itself, and the interface cannot leave
        an official day changed. An official day that is not in the list
        any more (the country was changed, or a year went by) is removed.
        """
        keep = {day.day.isoformat() for day in days}
        with self.store.lock:
            for (stored,) in self.store.connection.execute(
                "SELECT day FROM special_day WHERE official = 1"
            ).fetchall():
                if stored not in keep:
                    self.store.connection.execute(
                        "DELETE FROM special_day WHERE day = ?", (stored,)
                    )
            self.store.connection.commit()
        for day in days:
            self._write_day(
                SpecialDay(
                    day.day,
                    day.name,
                    day.kind,
                    day.ends_at,
                    True,
                    day.name_en,
                )
            )
