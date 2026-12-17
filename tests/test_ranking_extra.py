"""Tests for the rule-made ranking examples."""

from eval import golden, ranking_extra


def stated(text: str, item: ranking_extra.Skill) -> bool:
    """Say whether a CV text states a skill by name or alias."""
    return item.name in text or item.alias in text


def test_the_set_is_the_same_each_time() -> None:
    """Making the set twice gives the same text."""
    first = [e.model_dump_json() for e in ranking_extra.make()]
    again = [e.model_dump_json() for e in ranking_extra.make()]
    assert first == again


def test_the_set_has_the_planned_size() -> None:
    """Every domain gives its postings and every pool has eight CVs."""
    found = ranking_extra.make()
    want = len(ranking_extra.DOMAINS) * ranking_extra.POSTINGS_PER_DOMAIN
    assert len(found) == want
    assert all(len(e.candidates) == 8 for e in found)


def test_a_grade_is_the_count_of_required_skills() -> None:
    """The label rule holds for every CV of every pool."""
    for example, required in ranking_extra.build():
        for candidate in example.candidates:
            count = sum(stated(candidate.cv_text or "", s) for s in required)
            assert count == candidate.relevance, example.id


def test_every_example_is_on_the_dev_side() -> None:
    """No group falls on the held-out side."""
    for example in ranking_extra.make():
        assert example.split == golden.split_for(example.group) == "dev"

