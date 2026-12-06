import pytest

from src.knowledge import not_skills


@pytest.mark.parametrize(
    "name",
    [
        "Managing the data science project lifecycle end to end",
        "Contributing to the internal AI community",
        "Ability to collaborate cross-functionally",
        "Work in harmony with internal teams and external stakeholders",
        "Analytical thinking, effective problem solving, planning, and more",
        "Problem-solving mindset",
        "team player with strong communication",
        "hybrid working",
        "domestic or international travel",
    ],
)
def test_a_task_or_a_trait_is_no_skill(name: str) -> None:
    assert not_skills.reason(name)


@pytest.mark.parametrize(
    "name",
    [
        "Python",
        "Machine Learning",
        "Monitoring tools",
        "Microsoft Azure",
        "project management",
        "Working capital",
        "Claude Agent SDK",
        "iletişim",
        "Node.js",
    ],
)
def test_a_plain_skill_name_passes(name: str) -> None:
    assert not_skills.reason(name) is None
