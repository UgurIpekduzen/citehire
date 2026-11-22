"""The demo scenario stays well formed and free of real people.

The expected statuses are the author's; here only the shape is checked
(five statuses for each judged candidate, known keys, a repeated CV that
names an existing candidate) and that the identity lines are generated and
the same on every run.
"""

from eval import demo, demo_set
from src.identity import detect, scan

KEYS = [c.key for c in demo_set.CANDIDATES]
REQUIREMENTS = {p.key: p.requirements for p in demo_set.POSTINGS}


def test_every_candidate_has_a_posting_and_a_unique_key() -> None:
    assert len(set(KEYS)) == len(KEYS)
    assert {c.posting for c in demo_set.CANDIDATES} <= set(REQUIREMENTS)


def test_expected_statuses_match_the_requirements() -> None:
    for c in demo_set.CANDIDATES:
        if c.expected:
            assert len(c.expected) == len(REQUIREMENTS[c.posting])
            assert set(c.expected) <= {*demo_set.STATUSES}


def test_a_repeat_and_an_order_name_real_candidates() -> None:
    for c in demo_set.CANDIDATES:
        assert not c.duplicate_of or c.duplicate_of in KEYS
        assert set(c.below) <= set(KEYS)


def test_the_quotes_are_in_the_posting() -> None:
    for p in demo_set.POSTINGS:
        for _, _, _, quote in p.requirements:
            assert quote in p.text


def test_identity_is_the_same_on_every_run() -> None:
    assert demo.identity("D01") == demo.identity("D01")
    assert demo.identity("D01") != demo.identity("D02")


def test_the_identity_lines_are_separated() -> None:
    for c in demo_set.CANDIDATES:
        text = demo.cv_text(c)
        values = demo.identity(c.key)
        content = detect.separate(text).content
        for field in ("name", "email", "phone"):
            assert values[field] not in content
        assert scan.scan(content) == set() or c.key == "D10"


def test_accepted_differences_name_real_cells() -> None:
    cells = {
        (c.key, req[0])
        for c in demo_set.CANDIDATES
        if c.expected
        for req in REQUIREMENTS[c.posting]
    }
    assert set(demo_set.ACCEPTED_CELLS) <= cells


def test_the_too_long_cv_is_too_long_for_the_model() -> None:
    from src.knowledge import requirement_match

    long_cv = next(c for c in demo_set.CANDIDATES if c.refused)
    text = demo.cv_text(long_cv)
    assert requirement_match.too_long(text) != ""
    assert len(text) < 20_000
