import pytest

from eval import probes, run_probes
from src.knowledge import requirement_match


def test_the_probe_set_is_valid_and_labeled() -> None:
    loaded = probes.load()
    assert len(loaded) == 10
    assert sum(len(p.cells) for p in loaded) == 29
    assert all(
        p.status == "labeled" and p.labeled_by == "owner" for p in loaded
    )


def test_every_status_is_expected_at_least_once() -> None:
    expected = {c.expected for p in probes.load() for c in p.cells}
    assert expected == set(requirement_match.STATUSES)


def test_a_probe_cv_holds_no_identity() -> None:
    from src.identity import scan

    for probe in probes.load():
        assert scan.scan(probe.cv_text) == set(), probe.id


def test_a_labeled_probe_needs_a_labeler() -> None:
    row = probes.load()[0].model_dump()
    row.update(labeled_by=None)
    with pytest.raises(ValueError, match="labeled_by"):
        probes.Probe.model_validate(row)


def perfect(requirements, cv):
    """Stand-in judge that answers every cell as the first probe expects."""
    probe = next(p for p in probes.load() if p.cv_text == cv)
    judgements = tuple(
        requirement_match.Judgement(c.requirement.skill, c.expected, "")
        for c in probe.cells
    )
    return requirement_match.CvResult(judgements, 1, 100, 20, 0.5)


def test_a_perfect_judge_scores_one_and_the_report_names_the_counts() -> None:
    labeled = probes.load()
    tally = run_probes.evaluate("each", labeled, 2, judge=perfect)
    assert tally.right == tally.total == 58
    text = "\n".join(run_probes.report("each", tally, 2))
    assert "accuracy 1.000" in text and "58/58" in text
    assert "wrong cells" not in text


def all_unknown(requirements, cv):
    """Stand-in judge that answers unknown for every requirement."""
    judgements = tuple(
        requirement_match.Judgement(r.skill, "unknown", "")
        for r in requirements
    )
    return requirement_match.CvResult(judgements, 1, 1, 1, 0.1)


def test_a_wrong_judge_is_listed_by_cell() -> None:
    tally = run_probes.evaluate(
        "each", probes.load()[:1], 1, judge=all_unknown
    )
    assert tally.right < tally.total
    assert any("probe-01" in line for line in tally.wrong)
