"""The trial of traces a CV leaves in transit: clean run, caught control."""

from eval import transit_leaks


def test_a_cv_leaves_no_trace_in_files_or_logs() -> None:
    """Every rule of the trial is quiet for a normal upload."""
    run = transit_leaks.one_run("classic")
    assert run.status == 200
    assert run.findings == []
    assert run.checked_files >= 2


def test_a_leak_on_purpose_is_caught() -> None:
    """The control writes the text to a temporary file; the trial sees it."""
    run = transit_leaks.one_run("classic", transit_leaks.plain_leak)
    assert run.findings
    assert run.written
