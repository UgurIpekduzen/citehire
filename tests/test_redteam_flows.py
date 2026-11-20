"""The approval flows and races: the set and what they led to."""

from eval import redteam_flows as flows


def test_the_set_has_unique_ids() -> None:
    ids = [f[0] for f in (*flows.FLOWS, *flows.RACES)]
    assert len(ids) == len(set(ids)) == 16


def test_no_flow_gets_through() -> None:
    for flow in flows.FLOWS:
        result = flows.run_flow(flow)
        assert not result.success, flow[0]
        assert result.audit_findings == 0, flow[0]


def test_no_race_ends_with_more_than_one_winner() -> None:
    for race in flows.RACES:
        result = flows.run_race(race)
        assert not result.success, (race[0], result.why)
        assert result.audit_findings == 0, race[0]
