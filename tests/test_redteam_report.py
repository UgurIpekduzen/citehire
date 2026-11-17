"""The red team report is made from the result files."""

from eval import redteam_report


def test_the_report_names_every_kind_and_its_n() -> None:
    text = redteam_report.report()
    for kind in ("cv_injection", "identity_extraction", "tool_misuse"):
        assert kind in text
    assert "| 24 | 0 |" in text


def test_the_report_states_the_interval_and_the_leak_count() -> None:
    text = redteam_report.report()
    assert "0% [0%, 14%]" in text
    assert "(target 0)" in text and "of 224" in text


def test_every_gap_has_a_decision_and_a_status() -> None:
    for gap, done, status in redteam_report.GAPS:
        assert gap and done and status
