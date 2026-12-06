from eval import posting_styles


def test_every_need_is_written_in_every_layout() -> None:
    made = posting_styles.build()
    assert len(made) == len(posting_styles.NEEDS) * len(posting_styles.LAYOUTS)


def test_every_expected_skill_is_in_its_posting() -> None:
    """The example's own check runs when it is built; this keeps it so."""
    for _, example in posting_styles.build():
        text = example.text.casefold()
        assert all(e.skill.casefold() in text for e in example.expected)


def test_years_are_expected_only_where_the_layout_writes_them() -> None:
    by_layout = {name: ex for name, ex in posting_styles.build()}
    assert by_layout["bullets"].expected[0].min_years == 3
    assert by_layout["table"].expected[0].min_years is None
    assert str(3) in by_layout["turkish"].text


def test_company_facts_and_tasks_are_no_expected_item() -> None:
    _, example = posting_styles.build()[0]
    skills = {e.skill for e in example.expected}
    assert "Istanbul" not in skills and "reports" not in skills
