"""The error analysis: every failed case has a cause, and the counts add up."""

from eval import error_analysis as analysis


def test_every_failed_case_has_a_cause() -> None:
    assert analysis.all_failed() <= analysis.classified()


def test_no_cause_is_given_to_a_case_that_did_not_fail() -> None:
    assert analysis.classified() <= analysis.all_failed()


def test_every_case_names_a_known_cause() -> None:
    assert {c[3] for c in analysis.CASES} <= set(analysis.CAUSES)


def test_the_counts_add_up_to_the_cases() -> None:
    assert sum(analysis.counts().values()) == len(analysis.CASES)


def test_the_report_names_the_three_most_frequent_causes() -> None:
    text = analysis.report()
    for cause, _ in analysis.counts().most_common(3):
        assert f"### {analysis.CAUSES[cause][0]}" in text
