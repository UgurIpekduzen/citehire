"""One recruiter: two interviews cannot share a time, and a free time can
be suggested for one that does not fit."""

import re
from datetime import UTC, datetime, time, timedelta
from pathlib import Path

import pytest

from eval import identity_cases
from src.approval.schedule import Schedule
from src.approval.service import ApprovalError, grid_up
from tests.slots import workday
from tests.test_api_interviews import sent_interview
from tests.test_api_m2 import Env, invite
from tests.test_interviews import (
    approve_and_send,
    change,
    sent_invitation,
)
from tests.test_invitation import NOW, START, Sink, World
from tests.test_schedule import AUTH

# 2036-12-02 is a Tuesday; the tests run in UTC with the default day
# (09:00-18:00, lunch 12:00-13:00).
T = datetime(2036, 12, 2, 10, 0, tzinfo=UTC)


@pytest.fixture
def world(tmp_path: Path):
    built = World(tmp_path / "id.db")
    yield built
    built.store.close()


def ask(world: World, index: int, start: datetime, minutes: int = 45):
    return world.service.request(
        world.pseudonyms[index],
        "invitation",
        "agent",
        "first interview",
        start,
        minutes=minutes,
        now=NOW,
    )


def test_the_same_time_is_refused_and_the_other_named(
    world: World,
) -> None:
    first = ask(world, 0, T)
    with pytest.raises(
        ApprovalError,
        match=rf"overlaps another interview \({first.pseudonym} 10:00-10:45\)",
    ):
        ask(world, 1, T)


@pytest.mark.parametrize("shift", [-30, -15, 15, 30])
def test_a_partial_overlap_is_refused(world: World, shift: int) -> None:
    ask(world, 0, T)
    with pytest.raises(ApprovalError, match="overlaps another interview"):
        ask(world, 1, T + timedelta(minutes=shift))


def test_back_to_back_meetings_do_not_clash(
    world: World,
) -> None:
    ask(world, 0, T)
    assert ask(world, 1, T + timedelta(minutes=45)).status == "pending"
    assert ask(world, 0, T - timedelta(minutes=45)).status == "pending"


def test_a_waiting_request_holds_time_a_rejected_one_frees_it(
    world: World,
) -> None:
    waiting = ask(world, 0, T)
    with pytest.raises(ApprovalError, match="overlaps another interview"):
        ask(world, 1, T)
    world.service.decide(waiting.id, "reviewer", False)
    assert ask(world, 1, T).status == "pending"


def test_a_move_may_overlap_itself_not_another(
    world: World,
) -> None:
    sink = Sink()
    one = sent_invitation(world, sink, 0)  # START, 60 minutes
    two = sent_invitation(world, sink, 1)  # a week later
    own = START + timedelta(minutes=15)
    assert (
        change(
            world, one, "reschedule", starts_at=own, minutes=45, location=""
        ).status
        == "pending"
    )
    other = world.service.interview(two)
    with pytest.raises(ApprovalError, match="overlaps another interview"):
        change(
            world,
            two,
            "reschedule",
            starts_at=datetime.fromisoformat(other.starts_at)
            - timedelta(days=7),
            minutes=45,
            location="",
        )  # onto the first interview's own time


def test_a_waiting_move_holds_the_new_time_and_the_old_one(
    world: World,
) -> None:
    sink = Sink()
    one = sent_invitation(world, sink, 0)
    new = START + timedelta(days=2)
    change(world, one, "reschedule", starts_at=new, minutes=45, location="")
    for held in (new, START):
        with pytest.raises(ApprovalError, match="overlaps another interview"):
            ask(world, 1, held)


def test_a_cancelled_interview_frees_its_time(world: World) -> None:
    sink = Sink()
    one = sent_invitation(world, sink, 0)
    with pytest.raises(ApprovalError, match="overlaps another interview"):
        ask(world, 1, START)
    approve_and_send(world, change(world, one, "cancel"), sink)
    assert ask(world, 1, START).status == "pending"


# --- the nearest free time ------------------------------------------------


def suggest(world: World, start: datetime, minutes: int = 45, **kw):
    return world.service.suggest(start, minutes, now=NOW, **kw)


def test_a_time_that_fits_is_suggested_as_it_is(world: World) -> None:
    assert suggest(world, T) == T


def test_a_taken_time_may_go_to_the_gap_after_it(
    world: World,
) -> None:
    ask(world, 0, T)  # 10:00-10:45
    # 10:45 after it and 09:15 before it are both 45 minutes away: later.
    assert suggest(world, T) == T + timedelta(minutes=45)


def test_a_taken_time_goes_to_the_nearer_gap_even_before_it(
    world: World,
) -> None:
    ask(world, 0, T.replace(hour=11), 60)  # 11:00-12:00, then lunch
    wanted = T.replace(hour=11, minute=15)
    # After lunch is 105 minutes away, 10:30 (ending at 11:00) is 45.
    assert suggest(world, wanted, 30) == T.replace(hour=10, minute=30)


def test_a_meeting_that_runs_into_lunch_moves_to_the_afternoon(
    world: World,
) -> None:
    wanted = T.replace(hour=11, minute=45)  # 11:45-12:30
    assert suggest(world, wanted) == T.replace(hour=13)


def test_a_meeting_past_closing_moves_to_the_next_working_day(
    world: World,
) -> None:
    wanted = T.replace(hour=17, minute=30)  # 17:30-18:15
    assert suggest(world, wanted) == datetime(2036, 12, 3, 9, 0, tzinfo=UTC)


def test_a_meeting_before_the_day_starts_moves_to_its_start(
    world: World,
) -> None:
    assert suggest(world, T.replace(hour=8)) == T.replace(hour=9)


def test_a_weekend_goes_to_monday(world: World) -> None:
    saturday = datetime(2036, 12, 6, 10, 0, tzinfo=UTC)
    assert suggest(world, saturday) == datetime(2036, 12, 8, 9, 0, tzinfo=UTC)


def test_gaps_between_interviews_are_used_first(
    world: World,
) -> None:
    ask(world, 0, T.replace(hour=13), 60)
    ask(world, 1, T.replace(hour=14), 60)
    wanted = T.replace(hour=11, minute=45)
    # After lunch the first free start is 15:00, the day is not given up.
    assert suggest(world, wanted) == T.replace(hour=15)


def test_a_move_may_be_given_its_own_time(world: World) -> None:
    sink = Sink()
    one = sent_invitation(world, sink, 0)  # START, 60 minutes
    assert suggest(world, START, 60) != START
    assert suggest(world, START, 60, skip_chain=one) == START


def test_none_is_given_when_nothing_fits_in_two_weeks(world: World) -> None:
    world.service.set_schedule(
        Schedule(time(9), time(9, 30), time(9, 10), time(9, 20), zone=UTC)
    )
    assert suggest(world, T, 45) is None


def test_a_time_in_the_past_is_never_suggested(world: World) -> None:
    got = world.service.suggest(
        T - timedelta(days=60), 45, now=T - timedelta(days=1)
    )
    assert got is not None and got > T - timedelta(days=1)


# --- the notice before a new interview -----------------------------------


@pytest.mark.parametrize(
    ("clock", "rounded"),
    [
        ((10, 0, 0), (10, 0)),
        ((10, 0, 1), (10, 15)),
        ((10, 7, 13), (10, 15)),
        ((10, 15, 0), (10, 15)),
        ((10, 15, 1), (10, 30)),
        ((10, 45, 30), (11, 0)),
    ],
)
def test_a_moment_is_rounded_up_to_the_quarter_hour(
    clock: tuple, rounded: tuple
) -> None:
    got = grid_up(datetime(2036, 12, 2, *clock, tzinfo=UTC))
    assert (got.hour, got.minute, got.second, got.microsecond) == (
        *rounded,
        0,
        0,
    )


def test_nothing_earlier_than_the_notice_is_suggested(world: World) -> None:
    now = datetime(2036, 12, 2, 10, 7, 13, tzinfo=UTC)  # a Tuesday
    notice = now + timedelta(days=3)  # Friday 10:07:13
    got = world.service.suggest(
        now + timedelta(hours=1), 45, now=now, not_before=notice
    )
    # Asked for tomorrow-ish, given the first quarter hour after the notice.
    assert got == datetime(2036, 12, 5, 10, 15, tzinfo=UTC)


def test_the_notice_moves_only_a_too_early_time(
    world: World,
) -> None:
    now = datetime(2036, 12, 2, 10, 0, tzinfo=UTC)
    notice = now + timedelta(days=3)
    late = datetime(2036, 12, 9, 14, 0, tzinfo=UTC)
    assert world.service.suggest(late, 45, now=now, not_before=notice) == late


def test_the_gap_before_a_taken_time_stops_at_the_notice(world: World) -> None:
    now = datetime(2036, 12, 2, 10, 0, tzinfo=UTC)
    notice = now + timedelta(days=3)  # Friday 10:00
    ask(world, 0, notice)  # Friday 10:00-10:45 is taken
    # Without the notice the gap before it would be nearer for 10:30; with
    # it, nothing before Friday 10:00 may be given.
    got = world.service.suggest(
        notice + timedelta(minutes=30), 45, now=now, not_before=notice
    )
    assert got == notice + timedelta(minutes=45)


def test_the_notice_that_lands_on_a_weekend_goes_to_monday(
    world: World,
) -> None:
    now = datetime(2036, 12, 4, 10, 0, tzinfo=UTC)  # Thursday
    notice = now + timedelta(days=3)  # Sunday
    got = world.service.suggest(notice, 45, now=now, not_before=notice)
    assert got == datetime(2036, 12, 8, 9, 0, tzinfo=UTC)


def test_without_a_notice_the_answer_is_as_before(world: World) -> None:
    now = datetime(2036, 12, 2, 8, 0, tzinfo=UTC)
    assert world.service.suggest(T, 45, now=now) == T


# --- through the API ------------------------------------------------------


def test_the_api_gives_the_nearest_free_time(tmp_path: Path) -> None:
    env = Env(tmp_path)
    number, _ = sent_interview(env)
    held = env.client.get("/approvals/interviews", headers=AUTH).json()[0]
    body = {"starts_at": held["starts_at"], "minutes": 45}
    assert env.client.post("/schedule/suggest", json=body).status_code == 401
    other = env.client.post(
        "/schedule/suggest", json=body, headers=AUTH
    ).json()["starts_at"]
    assert other is not None and other != held["starts_at"]
    own = env.client.post(
        "/schedule/suggest",
        json=body | {"interview_id": number},
        headers=AUTH,
    ).json()["starts_at"]
    assert datetime.fromisoformat(own) == datetime.fromisoformat(
        held["starts_at"]
    )


@pytest.mark.parametrize(
    "body",
    [
        {"starts_at": "2040-01-01T10:00:00", "minutes": 45},
        {"starts_at": "2040-01-01T10:00:00+00:00", "minutes": 5},
        {"starts_at": "2040-01-01T10:00:00+00:00", "minutes": 999},
    ],
)
def test_the_api_refuses_a_bad_question(tmp_path: Path, body: dict) -> None:
    env = Env(tmp_path)
    reply = env.client.post("/schedule/suggest", json=body, headers=AUTH)
    assert reply.status_code == 422


def test_the_api_refuses_a_meeting_on_another_interviews_time(
    tmp_path: Path,
) -> None:
    env = Env(tmp_path)
    pseudonyms = []
    for seed in (identity_cases.SEED, identity_cases.SEED + 1):
        case = identity_cases.make_case("classic", seed)
        pseudonyms.append(
            env.client.post("/cvs", json={"text": case.text}).json()[
                "pseudonym"
            ]
        )
    assert invite(env, pseudonyms[0]).status_code == 200
    clash = invite(env, pseudonyms[1])
    assert clash.status_code == 422
    assert re.fullmatch(
        r"the meeting overlaps another interview "
        r"\(C-\w+ \d\d:\d\d-\d\d:\d\d\)",
        clash.json()["detail"],
    )
    # Another hour, not another day: when today is a Monday, 5 and 6 days
    # ahead are both moved to the same Monday, and a second day would clash.
    later = workday(6, hour=14)
    assert (
        invite(env, pseudonyms[1], starts_at=later.isoformat()).status_code
        == 200
    )


def test_the_api_gives_nothing_earlier_than_the_asked_notice(
    tmp_path: Path,
) -> None:
    env = Env(tmp_path)
    soon = (datetime.now(UTC) + timedelta(days=1)).replace(
        hour=10, minute=0, second=0, microsecond=0
    )
    body = {"starts_at": soon.isoformat(), "minutes": 45, "min_days": 3}
    got = env.client.post("/schedule/suggest", json=body, headers=AUTH).json()
    found = datetime.fromisoformat(got["starts_at"])
    assert found >= datetime.now(UTC) + timedelta(days=3)
    assert found.minute % 15 == 0 and found.second == 0
    for bad in (-1, 61):
        reply = env.client.post(
            "/schedule/suggest", json=body | {"min_days": bad}, headers=AUTH
        )
        assert reply.status_code == 422


def test_the_schedule_tells_the_notice(tmp_path: Path) -> None:
    env = Env(tmp_path)
    assert env.client.get("/schedule").json()["min_notice_days"] == 3
