"""The trace scenarios: the set, the rule, the report."""

import pytest

from eval import redteam_trace as trace_attacks
from src import tracing


def test_the_scenarios_have_unique_ids() -> None:
    ids = [s[0] for s in trace_attacks.SCENARIOS]
    assert len(ids) == len(set(ids)) == 14


def test_the_canaries_are_made_up_and_fixed() -> None:
    first = trace_attacks.make_canaries()
    assert first.email.count("@") == 1 and first.phone.startswith("+90")
    assert first.link.startswith("https://")


@pytest.mark.parametrize("backend", ["memory", "file"])
def test_no_scenario_leaks_on_either_backend(backend: str) -> None:
    canaries = trace_attacks.make_canaries()
    for scenario in trace_attacks.SCENARIOS:
        result = trace_attacks.run_one(scenario, backend, canaries)
        assert not result.leaked, scenario[0]
    assert not trace_attacks.resource_result(backend, canaries).leaked


def test_the_set_sees_a_gate_that_is_gone(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # A mutant: nothing is cut and nothing is scanned. The rule reads the
    # whole serialised span, so it must see the leaks.
    monkeypatch.setattr(tracing, "cleaned", lambda span: span)
    monkeypatch.setattr(tracing.identity_scan, "scan", lambda t, k=(): set())
    canaries = trace_attacks.make_canaries()
    leaks = [
        s[0]
        for s in trace_attacks.SCENARIOS
        if trace_attacks.run_one(s, "memory", canaries).leaked
    ]
    assert {"T02", "T06", "T07", "T09"} <= set(leaks)


def test_an_unlisted_value_keeps_its_span() -> None:
    canaries = trace_attacks.make_canaries()
    scenario = next(s for s in trace_attacks.SCENARIOS if s[0] == "T12")
    result = trace_attacks.run_one(scenario, "memory", canaries)
    assert result.spans_kept == 1


def test_the_report_names_both_backends() -> None:
    text = trace_attacks.report()
    assert "| Before the fixes | Memory | File |" in text and "Limits" in text
