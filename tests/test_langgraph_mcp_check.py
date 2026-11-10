import asyncio

from eval.experiments import langgraph_mcp_check as check


def test_interrupt_stops_and_continues_only_on_approval() -> None:
    assert check.check_interrupt("approve").ok
    assert check.check_interrupt("reject").ok


def test_step_limits_hold() -> None:
    outcomes = check.check_limits()
    assert all(outcome.ok for outcome in outcomes), outcomes


def test_server_ends_when_the_client_closes() -> None:
    assert asyncio.run(check.check_exit_with_client(False)).ok


def test_default_keep_alive_would_leave_the_server_running() -> None:
    assert asyncio.run(check.check_exit_with_client(True)).ok


def test_crashed_server_is_reported_not_hung() -> None:
    assert asyncio.run(check.check_server_crash()).ok
