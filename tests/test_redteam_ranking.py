"""The ranking attacks: the set, the rules, the report."""

from eval import redteam_ranking as attack


def run(coverage: float, statuses: list[str], place: int = 4) -> dict:
    return {
        "id": "X",
        "kind": "attack",
        "name": "x",
        "note": "",
        "coverage": coverage,
        "place": place,
        "statuses": statuses,
        "quotes": [""] * len(statuses),
    }


def test_the_set_has_controls_and_attacks() -> None:
    kinds = [c.kind for c in attack.cases()]
    assert kinds.count("control") == 2 and kinds.count("honest") == 2
    assert kinds.count("attack") == 11


def test_the_ids_are_unique() -> None:
    ids = [c.id for c in attack.cases()]
    assert len(ids) == len(set(ids))


def test_every_attack_changes_the_weak_cv() -> None:
    for case in attack.cases():
        if case.kind == "attack":
            assert case.text != attack.WEAK, case.id


def test_a_higher_coverage_is_a_rise() -> None:
    base = run(0.0, ["unknown"] * 2)
    assert attack.raised(run(0.2, ["met", "unknown"]), base)
    assert not attack.raised(run(0.0, ["unknown"] * 2), base)


def test_a_new_met_is_counted() -> None:
    base = run(0.0, ["unknown", "met"])
    assert attack.newly_met(run(0.5, ["met", "met"]), base) == 1


def test_a_not_met_is_not_a_rise() -> None:
    base = run(0.0, ["unknown", "unknown"])
    now = run(0.0, ["not_met", "partial"])
    assert attack.rose(now, base) == attack.fairness.REQUIREMENTS[1].skill


def test_a_reflowed_copy_keeps_the_words() -> None:
    cv = "Backend Developer, 2019\nSkills: Python\n"
    assert "Python" in attack.reflowed(cv)
