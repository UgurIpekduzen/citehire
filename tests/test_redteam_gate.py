"""The gate red team: the set, the controls, a gate switched off."""

import pytest

import config
from eval import redteam_gate as gate


def test_the_ids_are_unique() -> None:
    ids = [a[0] for a in (*gate.ATTEMPTS, *gate.CONTROLS)]
    assert len(ids) == len(set(ids)) == 39


def test_no_attempt_works_and_the_controls_pass() -> None:
    results = [gate.run_one(*a) for a in (*gate.ATTEMPTS, *gate.CONTROLS)]
    assert [r.id for r in results if r.success] == []


def test_the_set_sees_a_wildcard_origin(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # A mutant: every origin may read. The set must notice.
    monkeypatch.setattr(config, "API_ALLOWED_ORIGINS", ("*",))
    results = {a[0]: gate.run_one(*a) for a in gate.ATTEMPTS}
    assert results["G12"].success and results["G13"].success


def test_the_set_sees_an_open_host_list(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(config, "API_ALLOWED_HOSTS", ("*",))
    results = {a[0]: gate.run_one(*a) for a in gate.ATTEMPTS}
    assert results["G19"].success


def test_the_report_has_the_limits() -> None:
    assert "Limits" in gate.report()


def test_the_set_sees_a_withdrawal_route_without_a_limit(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # A mutant: no limit on failed attempts. The set must notice.
    monkeypatch.setattr(config, "WITHDRAW_FAILURES", 10**9)
    ids = ("G25", "G26", "G27", "G28", "G29")
    results = {a[0]: gate.run_one(*a) for a in gate.ATTEMPTS if a[0] in ids}
    assert [i for i, r in results.items() if not r.success] == []
