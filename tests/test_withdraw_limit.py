"""The failed attempts at the withdrawal route are counted and limited."""

from pathlib import Path

import pytest

import config
from src.api.limits import AttemptWindow
from src.approval.audit import audit
from tests.test_api_m2 import Env
from tests.test_api_origins import ADA, apply_to, open_posting, withdraw


class Clock:
    """A clock the test moves by hand."""

    def __init__(self) -> None:
        self.now = 1000.0

    def __call__(self) -> float:
        return self.now


@pytest.fixture
def env(tmp_path: Path):
    built = Env(tmp_path)
    with built.client:
        yield built
    built.store.close()


def fill(env: Env, count: int | None = None) -> None:
    """Make failed attempts until the window is full."""
    for n in range(count or config.WITHDRAW_FAILURES):
        assert withdraw(env, f"WrongCode{n}").status_code == 404


def test_a_window_blocks_at_the_limit_and_opens_again() -> None:
    clock = Clock()
    window = AttemptWindow(3, 60, clock)
    assert [window.fail() for _ in range(3)] == [False, False, True]
    assert window.wait() == 60
    clock.now += 59
    assert window.wait() == 1
    clock.now += 1
    assert window.wait() == 0


def test_an_attempt_that_was_refused_does_not_count() -> None:
    """Asking while the window is full cannot lengthen the block."""
    clock = Clock()
    window = AttemptWindow(2, 10, clock)
    window.fail()
    window.fail()
    for _ in range(50):
        assert window.wait() > 0
    clock.now += 10
    assert window.wait() == 0


def test_failures_below_the_limit_leave_the_route_open(env: Env) -> None:
    posting_id = open_posting(env)
    code = apply_to(env, ADA, posting_id).json()["withdraw_code"]
    fill(env, config.WITHDRAW_FAILURES - 1)
    assert withdraw(env, code).status_code == 200


def test_a_full_window_refuses_even_a_right_code(env: Env) -> None:
    posting_id = open_posting(env)
    code = apply_to(env, ADA, posting_id).json()["withdraw_code"]
    fill(env)
    blocked = withdraw(env, code)
    assert blocked.status_code == 429
    assert int(blocked.headers["retry-after"]) > 0
    assert code not in blocked.text
    assert len(env.client.get("/cvs").json()) == 1


def test_the_right_code_works_when_the_window_has_moved_on(env: Env) -> None:
    posting_id = open_posting(env)
    code = apply_to(env, ADA, posting_id).json()["withdraw_code"]
    clock = Clock()
    env.app.state.services.withdraw_limit = AttemptWindow(
        config.WITHDRAW_FAILURES, config.WITHDRAW_WINDOW_SECONDS, clock
    )
    fill(env)
    assert withdraw(env, code).status_code == 429
    clock.now += config.WITHDRAW_WINDOW_SECONDS
    assert withdraw(env, code).status_code == 200


def test_a_successful_withdrawal_does_not_reset_the_count(env: Env) -> None:
    posting_id = open_posting(env)
    code = apply_to(env, ADA, posting_id).json()["withdraw_code"]
    fill(env, config.WITHDRAW_FAILURES - 1)
    assert withdraw(env, code).status_code == 200
    assert withdraw(env, "AnotherWrongOne").status_code == 404
    assert withdraw(env, "AndOneMore").status_code == 429


def test_the_refusals_are_written_down_without_the_code(env: Env) -> None:
    fill(env)
    assert withdraw(env, "ShouldBeRefused").status_code == 429
    rows = env.app.state.services.approvals.log.refusals()
    withdrawals = [row for row in rows if row[1] == "withdraw"]
    codes = [row[2] for row in withdrawals]
    assert codes.count("unknown-code") == config.WITHDRAW_FAILURES
    assert codes.count("blocked") == 1
    assert all(row[4] == "" and row[3] is None for row in withdrawals)
    assert "WrongCode" not in repr(rows)


def test_a_flood_of_refused_attempts_writes_one_more_row(env: Env) -> None:
    fill(env)
    before = len(env.app.state.services.approvals.log.refusals())
    for _ in range(100):
        assert withdraw(env, "Flood").status_code == 429
    after = len(env.app.state.services.approvals.log.refusals())
    assert after == before


def test_the_audit_reports_the_withdrawal_refusals(env: Env) -> None:
    fill(env)
    report = audit(env.store)
    codes = dict(report.refused_by_code)
    assert codes.get("unknown-code") == config.WITHDRAW_FAILURES
    assert codes.get("blocked") == 1
