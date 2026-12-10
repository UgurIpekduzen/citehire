"""The working day, the lunch break and the zone of an interview."""

from datetime import UTC, date, datetime, time, timedelta, timezone
from pathlib import Path

import pytest

import config
from src.approval import holidays
from src.approval.schedule import (
    Schedule,
    ScheduleError,
    SpecialDay,
)
from src.approval.service import ApprovalError, ApprovalService
from src.identity.store import IdentityStore
from tests.slots import workday
from tests.test_api_interviews import LATER, reschedule, sent_interview
from tests.test_api_m2 import AUTH, Env
from tests.test_approval import NOW, Fixture

PLAN = Schedule(time(9), time(18), time(12), time(13), zone=UTC)
ISTANBUL = timezone(timedelta(hours=3))


@pytest.fixture
def fx(tmp_path: Path):
    fixture = Fixture(tmp_path / "id.db")
    yield fixture
    fixture.store.close()


def at(hour: int, minute: int = 0, zone: timezone = UTC) -> datetime:
    return datetime(2026, 12, 1, hour, minute, tzinfo=zone)


@pytest.mark.parametrize(
    ("start", "minutes"),
    [
        (at(9), 45),  # the first minute of the day
        (at(11, 15), 45),  # ends when the lunch break starts
        (at(13), 60),  # starts when it ends
        (at(17, 15), 45),  # ends when the day ends
    ],
)
def test_a_meeting_inside_the_day_and_clear_of_lunch_fits(
    start: datetime, minutes: int
) -> None:
    assert PLAN.problem(start, minutes) is None


@pytest.mark.parametrize(
    ("start", "minutes", "words"),
    [
        (at(8, 30), 45, "working hours (09:00-18:00)"),
        (at(17, 30), 45, "working hours (09:00-18:00)"),
        (at(23, 30), 60, "working hours (09:00-18:00)"),
        (at(11, 30), 45, "lunch break (12:00-13:00)"),
        (at(12, 0), 30, "lunch break (12:00-13:00)"),
        (at(12, 45), 30, "lunch break (12:00-13:00)"),
        (at(10, 0), 240, "lunch break (12:00-13:00)"),
    ],
)
def test_a_meeting_outside_the_day_or_in_lunch_is_refused(
    start: datetime, minutes: int, words: str
) -> None:
    assert words in (PLAN.problem(start, minutes) or "")


def test_the_hours_are_those_of_the_zone_not_of_utc() -> None:
    # 07:30 UTC is 10:30 in Istanbul: inside the day there, outside in UTC.
    plan = Schedule(time(9), time(18), time(12), time(13), zone=ISTANBUL)
    start = at(7, 30)
    assert plan.problem(start, 45) is None
    assert PLAN.problem(start, 45) is not None
    # 09:30 UTC is 12:30 in Istanbul: lunch there.
    assert "lunch" in (plan.problem(at(9, 30), 30) or "")


def test_a_time_is_written_in_the_local_clock_with_its_offset() -> None:
    plan = Schedule(time(9), time(18), time(12), time(13), zone=ISTANBUL)
    assert (
        plan.when_text(at(7, 30))
        == "Tuesday, 1 December 2026, 10:30 (UTC+03:00)"
    )
    assert (
        PLAN.when_text(at(7, 30))
        == "Tuesday, 1 December 2026, 07:30 (UTC+00:00)"
    )


def test_a_turkish_e_mail_writes_the_day_in_turkish() -> None:
    """The month and weekday follow the e-mail's language, not the server."""
    plan = Schedule(time(9), time(18), time(12), time(13), zone=ISTANBUL)
    assert (
        plan.when_text(at(7, 30), "tr")
        == "1 Aralık 2026 Salı, 10:30 (UTC+03:00)"
    )


def test_the_hours_come_from_the_environment(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv(config.TIMEZONE_VARIABLE, "Europe/Istanbul")
    monkeypatch.setenv(config.WORK_START_VARIABLE, "08:30")
    monkeypatch.setenv(config.LUNCH_END_VARIABLE, "13:30")
    plan = Schedule.from_config()
    assert (plan.work_start, plan.work_end) == (time(8, 30), time(18))
    assert (plan.lunch_start, plan.lunch_end) == (time(12), time(13, 30))
    assert plan.now_offset() == "UTC+03:00"


@pytest.mark.parametrize(
    ("variable", "value"),
    [
        (config.TIMEZONE_VARIABLE, "Mars/Olympus"),
        (config.WORK_START_VARIABLE, "nine"),
        (config.WORK_START_VARIABLE, "19:00"),
        (config.LUNCH_START_VARIABLE, "08:00"),
        (config.LUNCH_END_VARIABLE, "18:30"),
    ],
)
def test_a_wrong_setting_stops_with_a_clear_error(
    monkeypatch: pytest.MonkeyPatch, variable: str, value: str
) -> None:
    monkeypatch.setenv(variable, value)
    with pytest.raises(config.ConfigError):
        Schedule.from_config()


@pytest.mark.parametrize(
    ("hour", "minute", "words"),
    [(8, 0, "working hours"), (12, 15, "lunch break"), (17, 45, "working")],
)
def test_the_service_refuses_a_time_outside_the_hours(
    fx: Fixture, hour: int, minute: int, words: str
) -> None:
    start = datetime(2026, 11, 23, hour, minute, tzinfo=UTC)
    with pytest.raises(ApprovalError, match=words):
        fx.service.request(
            fx.pseudonym, "invitation", "agent", "first interview",
            start, now=NOW,
        )  # fmt: skip
    assert fx.service.pending() == []


YEARS = (2026, 2027)


def test_the_api_gives_the_hours(tmp_path: Path) -> None:
    env = Env(tmp_path)
    got = env.client.get("/schedule").json()
    assert got == {
        "work_start": "09:00",
        "work_end": "18:00",
        "lunch_start": "12:00",
        "lunch_end": "13:00",
        "timezone": "UTC",
        "work_days": [1, 2, 3, 4, 5],
        "special_days": [],
        "min_notice_days": 3,
        "offset": "UTC+00:00",
        "offset_minutes": 0,
        "country": "TR",
        "online_meetings": False,
    }


def test_the_api_refuses_a_reschedule_into_lunch_or_after_hours(
    tmp_path: Path,
) -> None:
    env = Env(tmp_path)
    number, _ = sent_interview(env)
    for hour, words in ((12, "lunch break"), (19, "working hours")):
        reply = reschedule(env, number, starts_at=workday(9, hour).isoformat())
        assert reply.status_code == 422
        assert words in reply.json()["detail"]
    assert reschedule(env, number, starts_at=LATER).status_code == 200


def test_the_schedule_endpoint_needs_no_key(tmp_path: Path) -> None:
    env = Env(tmp_path)
    assert env.client.get("/schedule").status_code == 200
    assert AUTH  # the approval routes are the ones that ask for it


NEW = {
    "work_start": "08:00",
    "work_end": "16:00",
    "lunch_start": "11:30",
    "lunch_end": "12:30",
}


def test_interface_hours_replace_defaults_and_persist(
    tmp_path: Path,
) -> None:
    env = Env(tmp_path)
    reply = env.client.put("/schedule", json=NEW, headers=AUTH)
    assert reply.status_code == 200
    assert {k: reply.json()[k] for k in NEW} == NEW
    assert env.client.get("/schedule").json()["work_end"] == "16:00"
    number, _ = sent_interview(env)
    # 17:00 was inside the old day and is after the new one.
    late = reschedule(env, number, starts_at=workday(9, 17).isoformat())
    assert late.status_code == 422
    assert reschedule(env, number, starts_at=LATER).status_code == 200
    reopened = ApprovalService(env.store)
    assert reopened.schedule.work_start == time(8)


def test_the_hours_are_read_at_every_use(fx: Fixture) -> None:
    start = datetime(2026, 11, 23, 8, 30, tzinfo=UTC)
    with pytest.raises(ApprovalError, match="working hours"):
        fx.service.request(
            fx.pseudonym, "invitation", "agent", "first interview",
            start, now=NOW,
        )  # fmt: skip
    fx.service.set_schedule(
        Schedule(time(8), time(16), time(11, 30), time(12, 30), zone=UTC)
    )
    made = fx.service.request(
        fx.pseudonym, "invitation", "agent", "first interview",
        start, now=NOW,
    )  # fmt: skip
    assert made.status == "pending"


def test_changing_the_hours_needs_the_key(tmp_path: Path) -> None:
    env = Env(tmp_path)
    assert env.client.put("/schedule", json=NEW).status_code == 401
    assert env.client.get("/schedule").json()["work_start"] == "09:00"


@pytest.mark.parametrize(
    ("change", "words"),
    [
        ({"work_end": "08:00"}, "must end after it starts"),
        ({"lunch_start": "07:00"}, "inside the working day"),
        ({"lunch_end": "19:00"}, "inside the working day"),
        ({"lunch_start": "13:00"}, "inside the working day"),
    ],
)
def test_hours_that_make_no_day_are_refused_and_change_nothing(
    tmp_path: Path, change: dict, words: str
) -> None:
    env = Env(tmp_path)
    reply = env.client.put("/schedule", json=NEW | change, headers=AUTH)
    assert reply.status_code == 422
    assert words in reply.json()["detail"]
    assert env.client.get("/schedule").json()["work_start"] == "09:00"


@pytest.mark.parametrize("value", ["9:00", "24:00", "ab:cd", "", "12:60"])
def test_a_badly_written_time_is_refused(tmp_path: Path, value: str) -> None:
    env = Env(tmp_path)
    reply = env.client.put(
        "/schedule", json=NEW | {"work_start": value}, headers=AUTH
    )
    assert reply.status_code == 422


def test_the_interface_zone_changes_the_hours_clock(
    tmp_path: Path,
) -> None:
    env = Env(tmp_path)
    reply = env.client.put(
        "/schedule", json=NEW | {"timezone": "Europe/Istanbul"}, headers=AUTH
    )
    assert reply.status_code == 200
    assert reply.json()["timezone"] == "Europe/Istanbul"
    assert reply.json()["offset"] == "UTC+03:00"
    service = ApprovalService(env.store)
    # 07:00 UTC is 10:00 in Istanbul: inside the day 08:00-16:00 there.
    service.check_slot(workday(9, 7), 30, "")
    # 14:00 UTC is 17:00 there: after the day (it was inside in UTC).
    with pytest.raises(ApprovalError, match="working hours"):
        service.check_slot(workday(9, 14), 30, "")
    # 09:00 UTC is 12:00 there: the lunch break.
    with pytest.raises(ApprovalError, match="lunch break"):
        service.check_slot(workday(9, 9), 30, "")
    assert service.schedule.zone_name == "Europe/Istanbul"


def test_an_empty_zone_means_the_machine_clock(
    tmp_path: Path,
) -> None:
    env = Env(tmp_path)
    env.client.put(
        "/schedule", json=NEW | {"timezone": "Europe/Istanbul"}, headers=AUTH
    )
    kept = env.client.put("/schedule", json=NEW, headers=AUTH).json()
    assert kept["timezone"] == "Europe/Istanbul"
    machine = env.client.put(
        "/schedule", json=NEW | {"timezone": ""}, headers=AUTH
    ).json()
    assert machine["timezone"] == ""


@pytest.mark.parametrize("name", ["Mars/Olympus", "../etc/passwd", "x" * 65])
def test_an_unknown_zone_is_refused_and_changes_nothing(
    tmp_path: Path, name: str
) -> None:
    env = Env(tmp_path)
    reply = env.client.put(
        "/schedule", json=NEW | {"timezone": name}, headers=AUTH
    )
    assert reply.status_code == 422
    assert env.client.get("/schedule").json()["timezone"] == "UTC"


# 2026-12-01 is a Tuesday, 2026-12-05 a Saturday.
def plan_with(*days: SpecialDay, work_days=(1, 2, 3, 4, 5)) -> Schedule:
    return Schedule(
        time(9),
        time(18),
        time(12),
        time(13),
        zone=UTC,
        work_days=work_days,
        special_days=days,
    )


def test_a_weekend_is_a_day_off_unless_it_is_a_working_day() -> None:
    saturday = datetime(2026, 12, 5, 10, 0, tzinfo=UTC)
    assert "day off" in (plan_with().problem(saturday, 45) or "")
    open_on_saturday = plan_with(work_days=(1, 2, 3, 4, 5, 6))
    assert open_on_saturday.problem(saturday, 45) is None


def test_a_holiday_has_no_meetings_and_names_itself() -> None:
    day = SpecialDay(date(2026, 12, 1), "Yılbaşı", "holiday")
    got = plan_with(day).problem(at(10), 45)
    assert got == "the meeting falls on a holiday (Yılbaşı)"
    # The next day is an ordinary one.
    assert plan_with(day).problem(at(10) + timedelta(days=1), 45) is None


def test_a_short_day_ends_earlier_and_a_meeting_must_end_by_then() -> None:
    day = SpecialDay(date(2026, 12, 1), "Arife", "short", time(13, 0))
    plan = plan_with(day)
    assert plan.problem(at(10), 45) is None
    assert plan.problem(at(11, 30), 30) is None  # ends at 12:00
    ends = "the meeting must end by 13:00 on a short day (Arife)"
    assert plan.problem(at(13, 0), 30) == ends
    assert plan.problem(at(12, 30), 45) == ends
    # Lunch still counts on a short day that ends after it starts.
    assert "lunch break" in (plan.problem(at(11, 45), 30) or "")
    # A short day that ends before lunch never reaches it.
    early = plan_with(
        SpecialDay(date(2026, 12, 1), "Erken", "short", time(11))
    )
    assert early.problem(at(10, 30), 45) == (
        "the meeting must end by 11:00 on a short day (Erken)"
    )


def test_an_official_name_may_pass_the_typed_limit() -> None:
    """A name from the package is long, a name a person types is not."""
    long = "x" * 100
    assert SpecialDay(date(2026, 12, 1), long, "holiday", official=True)
    with pytest.raises(ScheduleError, match="longer than 60"):
        SpecialDay(date(2026, 12, 1), long, "holiday")
    with pytest.raises(ScheduleError, match="longer than 300"):
        SpecialDay(date(2026, 12, 1), "x" * 301, "holiday", official=True)


def test_a_holiday_on_a_weekday_wins_over_everything_else() -> None:
    day = SpecialDay(date(2026, 12, 1), "Tatil", "holiday")
    assert "holiday" in (plan_with(day).problem(at(12, 30), 30) or "")


@pytest.mark.parametrize(
    ("args", "words"),
    [
        ((date(2026, 12, 1), "  ", "holiday", None), "needs a name"),
        ((date(2026, 12, 1), "x" * 61, "holiday", None), "longer than 60"),
        ((date(2026, 12, 1), "Arife", "short", None), "needs an end time"),
        ((date(2026, 12, 1), "Tatil", "holiday", time(13)), "no end time"),
        ((date(2026, 12, 1), "Tatil", "closed", None), "holiday or a short"),
    ],
)
def test_a_special_day_that_says_nothing_or_twice_is_refused(
    args: tuple, words: str
) -> None:
    with pytest.raises(ScheduleError, match=words):
        SpecialDay(*args)


def test_a_week_without_a_working_day_is_refused() -> None:
    with pytest.raises(ScheduleError, match="at least one working day"):
        plan_with(work_days=())


def test_special_days_are_kept_and_replaced_by_date(tmp_path: Path) -> None:
    store = IdentityStore(tmp_path / "id.db", "k" * 40)
    try:
        service = ApprovalService(store)
        service.set_special_day(SpecialDay(date(2026, 12, 1), "A", "holiday"))
        service.set_special_day(
            SpecialDay(date(2026, 12, 1), "B", "short", time(13))
        )
        days = ApprovalService(store).schedule.special_days
        assert [(d.name, d.kind) for d in days] == [("B", "short")]
        assert service.remove_special_day(date(2026, 12, 1)) is not None
        assert service.remove_special_day(date(2026, 12, 1)) is None
        assert ApprovalService(store).schedule.special_days == ()
    finally:
        store.close()


def test_official_days_are_rewritten_and_locked(
    tmp_path: Path,
) -> None:
    store = IdentityStore(tmp_path / "id.db", "k" * 40)
    try:
        service = ApprovalService(store)
        service.hours.sync_official(holidays.official("TR", YEARS))
        days = service.schedule.special_days
        assert len(days) == len(holidays.official("TR", YEARS))
        assert all(d.official for d in days)
        # A second start writes the same list and changes nothing.
        service.hours.sync_official(holidays.official("TR", YEARS))
        assert service.schedule.special_days == days
        # No way to change or remove one, by the service or the store.
        with pytest.raises(ScheduleError, match="official holiday"):
            service.set_special_day(
                SpecialDay(date(2026, 10, 29), "Başka", "holiday")
            )
        with pytest.raises(ScheduleError, match="official holiday"):
            service.remove_special_day(date(2026, 10, 29))
        assert len(service.schedule.special_days) == len(days)
    finally:
        store.close()


def test_a_day_of_the_persons_own_stays_beside_the_official_ones(
    tmp_path: Path,
) -> None:
    store = IdentityStore(tmp_path / "id.db", "k" * 40)
    try:
        service = ApprovalService(store)
        service.hours.sync_official(holidays.official("TR", YEARS))
        own = SpecialDay(date(2026, 12, 24), "Köprü", "holiday")
        service.set_special_day(own)
        service.hours.sync_official(
            holidays.official("TR", YEARS)
        )  # the next start
        found = {d.day: d for d in service.schedule.special_days}
        assert found[own.day].official is False
        assert service.remove_special_day(own.day) is not None
        assert own.day not in {d.day for d in service.schedule.special_days}
    finally:
        store.close()


def test_a_day_on_a_date_made_official_later_gives_way(tmp_path: Path) -> None:
    store = IdentityStore(tmp_path / "id.db", "k" * 40)
    try:
        service = ApprovalService(store)
        service.set_special_day(
            SpecialDay(date(2026, 10, 29), "Eski", "holiday")
        )
        service.hours.sync_official(holidays.official("TR", YEARS))
        day = service.schedule.special(date(2026, 10, 29))
        assert (day.name, day.official) == ("Cumhuriyet Bayramı", True)
    finally:
        store.close()


def test_a_table_made_before_the_official_mark_is_upgraded(
    tmp_path: Path,
) -> None:
    store = IdentityStore(tmp_path / "id.db", "k" * 40)
    try:
        with store.lock:
            store.connection.execute(
                "CREATE TABLE special_day (day TEXT PRIMARY KEY, name TEXT, "
                "kind TEXT, ends_at TEXT)"
            )
            store.connection.execute(
                "INSERT INTO special_day VALUES "
                "('2026-10-29', 'Cumhuriyet Bayramı', 'holiday', NULL)"
            )
            store.connection.commit()
        service = ApprovalService(store)
        # The old row is there and not official until the list is written.
        assert service.schedule.special_days[0].official is False
        service.hours.sync_official(holidays.official("TR", YEARS))
        assert service.schedule.special(date(2026, 10, 29)).official is True
    finally:
        store.close()


def test_the_starting_list_has_the_dates_the_sources_give() -> None:
    days = {d.day: d for d in holidays.official("TR", YEARS)}
    # Law 2429: the holiday of 29 October starts at 13:00 on the 28th.
    assert days[date(2026, 10, 28)].kind == "short"
    assert days[date(2026, 10, 28)].ends_at == time(13)
    assert days[date(2026, 10, 29)].kind == "holiday"
    # Religious holidays: the eve is a half day, then 3 and 4 full days.
    assert days[date(2026, 3, 19)].kind == "short"
    assert [days[date(2026, 3, d)].kind for d in (20, 21, 22)] == [
        "holiday"
    ] * 3
    assert date(2026, 3, 23) not in days
    assert days[date(2026, 5, 26)].kind == "short"
    assert [days[date(2026, 5, d)].kind for d in range(27, 31)] == [
        "holiday"
    ] * 4
    assert date(2026, 5, 31) not in days
    assert days[date(2027, 3, 8)].kind == "short"
    assert date(2027, 3, 11) in days and date(2027, 3, 12) not in days
    assert date(2027, 5, 19) in days and date(2027, 5, 20) not in days
    # Every date of the list is once, and each holiday has no end time.
    assert len(days) == len(holidays.official("TR", YEARS))
    assert all(d.ends_at is None for d in days.values() if d.kind == "holiday")


def test_the_api_adds_and_removes_special_days(tmp_path: Path) -> None:
    env = Env(tmp_path)
    body = {"day": "2026-12-24", "name": "Yarım gün", "kind": "short"}
    assert env.client.put("/schedule/days", json=body).status_code == 401
    assert (
        env.client.put("/schedule/days", json=body, headers=AUTH).status_code
        == 422
    )  # a short day needs an end time
    reply = env.client.put(
        "/schedule/days", json=body | {"ends_at": "13:00"}, headers=AUTH
    )
    assert reply.status_code == 200
    assert reply.json()["special_days"] == [
        {
            "day": "2026-12-24",
            "name": "Yarım gün",
            "kind": "short",
            "ends_at": "13:00",
            "official": False,
            "name_en": "",
        }
    ]
    assert env.client.get("/schedule").json()["special_days"]
    assert env.client.delete("/schedule/days/2026-12-24").status_code == 401
    gone = env.client.delete("/schedule/days/2026-12-24", headers=AUTH)
    assert gone.status_code == 200 and gone.json()["special_days"] == []
    missing = env.client.delete("/schedule/days/2026-12-24", headers=AUTH)
    assert missing.status_code == 404
    assert missing.json()["detail"] == "no special day on this date"


def test_the_api_refuses_a_meeting_on_a_holiday_or_a_day_off(
    tmp_path: Path,
) -> None:
    env = Env(tmp_path)
    number, _ = sent_interview(env)
    target = workday(9)
    env.client.put(
        "/schedule/days",
        json={
            "day": target.date().isoformat(),
            "name": "Tatil",
            "kind": "holiday",
        },
        headers=AUTH,
    )
    held = reschedule(env, number, starts_at=target.isoformat())
    assert held.status_code == 422
    assert held.json()["detail"] == "the meeting falls on a holiday (Tatil)"
    saturday = target + timedelta(days=(6 - target.isoweekday()))
    off = reschedule(env, number, starts_at=saturday.isoformat())
    assert off.json()["detail"] == "the meeting falls on a day off"


def test_the_working_days_can_be_changed_and_must_not_be_empty(
    tmp_path: Path,
) -> None:
    env = Env(tmp_path)
    sat = {"work_days": [1, 2, 3, 4, 5, 6]}
    got = env.client.put("/schedule", json=NEW | sat, headers=AUTH).json()
    assert got["work_days"] == [1, 2, 3, 4, 5, 6]
    for bad in ([], [0], [8], [1, "x"]):
        reply = env.client.put(
            "/schedule", json=NEW | {"work_days": bad}, headers=AUTH
        )
        assert reply.status_code == 422
    kept = env.client.put("/schedule", json=NEW, headers=AUTH).json()
    assert kept["work_days"] == [1, 2, 3, 4, 5, 6]


def test_the_api_does_not_change_or_remove_an_official_day(
    tmp_path: Path,
) -> None:
    env = Env(tmp_path)
    env.app.state.services.approvals.hours.sync_official(
        holidays.official("TR", YEARS)
    )
    listed = env.client.get("/schedule").json()["special_days"]
    assert listed and all(d["official"] for d in listed)
    locked = "an official holiday cannot be changed"
    put = env.client.put(
        "/schedule/days",
        json={"day": "2026-10-29", "name": "Başka", "kind": "holiday"},
        headers=AUTH,
    )
    assert (put.status_code, put.json()["detail"]) == (422, locked)
    gone = env.client.delete("/schedule/days/2026-10-29", headers=AUTH)
    assert (gone.status_code, gone.json()["detail"]) == (422, locked)
    after = env.client.get("/schedule").json()["special_days"]
    assert after == listed


def test_the_list_of_turkey_is_the_one_written_by_hand_before() -> None:
    days = holidays.official("TR", YEARS)
    assert len(days) == 33
    assert {
        (d.day.isoformat(), d.kind)
        for d in days
        if d.day.month == 3 or d.day.isoformat() in ("2027-05-19",)
    } == {
        ("2026-03-19", "short"),
        ("2026-03-20", "holiday"),
        ("2026-03-21", "holiday"),
        ("2026-03-22", "holiday"),
        ("2027-03-08", "short"),
        ("2027-03-09", "holiday"),
        ("2027-03-10", "holiday"),
        ("2027-03-11", "holiday"),
        ("2027-05-19", "holiday"),
    }


def test_a_later_year_needs_no_list_written_by_hand() -> None:
    days = {d.day: d for d in holidays.official("TR", (2030,))}
    assert days[date(2030, 10, 29)].kind == "holiday"
    # Ramazan Bayramı 2030 starts on 4 February: its eve is a half day.
    assert days[date(2030, 2, 3)].kind == "short"
    assert days[date(2030, 2, 4)].kind == "holiday"


def test_another_country_gets_its_holidays_and_no_half_days() -> None:
    days = holidays.official("DE", YEARS)
    assert date(2026, 12, 25) in {d.day for d in days}
    assert {d.kind for d in days} == {"holiday"}
    assert date(2026, 10, 29) not in {d.day for d in days}


def test_a_code_that_is_no_country_is_refused() -> None:
    with pytest.raises(ValueError, match="not a country"):
        holidays.official("XX", YEARS)


def test_the_years_written_are_this_one_and_the_two_after() -> None:
    assert holidays.years_from(date(2026, 11, 16)) == (2026, 2027, 2028)


def test_a_country_change_swaps_the_official_days(tmp_path: Path) -> None:
    store = IdentityStore(tmp_path / "id.db", "k" * 40)
    try:
        service = ApprovalService(store)
        today = date(2026, 6, 1)
        service.sync_holidays(today)
        own = SpecialDay(date(2026, 12, 24), "Köprü", "holiday")
        service.set_special_day(own)
        assert service.schedule.special(date(2026, 10, 29)) is not None
        service.set_country("DE", today)
        found = {d.day: d for d in service.schedule.special_days}
        assert service.country == "DE"
        assert date(2026, 10, 29) not in found
        assert found[date(2026, 12, 25)].official is True
        assert found[own.day].official is False
        with pytest.raises(ScheduleError, match="not known"):
            service.set_country("XX", today)
        assert service.country == "DE"
    finally:
        store.close()


def test_the_api_changes_the_country_and_keeps_the_hours(
    tmp_path: Path,
) -> None:
    env = Env(tmp_path)
    body = {
        "work_start": "09:00",
        "work_end": "18:00",
        "lunch_start": "12:00",
        "lunch_end": "13:00",
    }
    reply = env.client.put(
        "/schedule", json=body | {"country": "DE"}, headers=AUTH
    )
    assert reply.status_code == 200
    assert reply.json()["country"] == "DE"
    assert env.client.get("/schedule").json()["country"] == "DE"
    assert env.client.get("/schedule").json()["special_days"]
    bad = env.client.put(
        "/schedule", json=body | {"country": "XX"}, headers=AUTH
    )
    assert bad.status_code == 422
    assert env.client.get("/schedule").json()["country"] == "DE"


def test_the_days_of_a_religious_holiday_are_numbered() -> None:
    names = {d.day: d.name for d in holidays.official("TR", YEARS)}
    assert names[date(2026, 3, 20)] == "Ramazan Bayramı 1. gün"
    assert names[date(2026, 3, 22)] == "Ramazan Bayramı 3. gün"
    assert names[date(2026, 5, 30)] == "Kurban Bayramı 4. gün"
    assert names[date(2026, 3, 19)] == "Ramazan Bayramı arifesi"


def test_a_day_of_two_holidays_keeps_the_other_name() -> None:
    names = {d.day: d.name for d in holidays.official("TR", YEARS)}
    assert names[date(2027, 5, 18)] == "Kurban Bayramı 3. gün"
    assert names[date(2027, 5, 19)].startswith("Atatürk'ü Anma")
    assert "Kurban" not in names[date(2027, 5, 19)]


def test_a_turkish_day_has_a_turkish_and_an_english_name() -> None:
    days = {d.day: d for d in holidays.official("TR", YEARS)}
    assert days[date(2027, 3, 9)].name_en == "Eid al-Fitr day 1"
    assert days[date(2027, 3, 8)].name_en == "Eid al-Fitr eve"
    assert days[date(2026, 10, 29)].name_en == "Republic Day"
    assert days[date(2026, 10, 28)].name_en == "Republic Day eve"
    # The day that ends Kurban Bayramı and is 19 May keeps one name.
    assert days[date(2027, 5, 19)].name_en.startswith("Commemoration")
    assert "Eid" not in days[date(2027, 5, 19)].name_en


def test_another_country_has_its_own_and_an_english_name() -> None:
    days = {d.day: d for d in holidays.official("DE", YEARS)}
    assert days[date(2026, 1, 1)].name == "Neujahr"
    assert days[date(2026, 1, 1)].name_en == "New Year's Day"


def test_the_store_keeps_both_names_and_upgrades_an_old_table(
    tmp_path: Path,
) -> None:
    store = IdentityStore(tmp_path / "id.db", "k" * 40)
    try:
        with store.lock:
            store.connection.execute(
                "CREATE TABLE special_day (day TEXT PRIMARY KEY, name TEXT, "
                "kind TEXT, ends_at TEXT, official INTEGER NOT NULL "
                "DEFAULT 0)"
            )
            store.connection.execute(
                "INSERT INTO special_day VALUES "
                "('2026-10-29', 'Cumhuriyet Bayramı', 'holiday', NULL, 1)"
            )
            store.connection.commit()
        service = ApprovalService(store)
        # The old row has no English name until the list is written.
        assert service.schedule.special_days[0].name_en == ""
        service.hours.sync_official(holidays.official("TR", YEARS))
        day = service.schedule.special(date(2026, 10, 29))
        assert (day.name, day.name_en) == (
            "Cumhuriyet Bayramı",
            "Republic Day",
        )
    finally:
        store.close()


def test_the_api_gives_the_english_name(tmp_path: Path) -> None:
    env = Env(tmp_path)
    env.app.state.services.approvals.sync_holidays(date(2026, 6, 1))
    listed = env.client.get("/schedule").json()["special_days"]
    days = {d["day"]: d for d in listed}
    assert days["2026-10-29"]["name_en"] == "Republic Day"
    assert days["2026-10-29"]["name"] == "Cumhuriyet Bayramı"
