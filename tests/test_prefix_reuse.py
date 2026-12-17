from eval import prefix_reuse
from src.knowledge import requirement_match
from src.knowledge.job_posting import Requirement

CV = "Backend developer. Python and PostgreSQL for five years."


def requirement(skill: str) -> Requirement:
    return Requirement(
        skill=skill, importance="required", quote=f"we need {skill}"
    )


def test_cv_first_shares_the_start_between_requirements() -> None:
    a = prefix_reuse.cv_first_messages(requirement("Python"), CV)
    b = prefix_reuse.cv_first_messages(requirement("Docker"), CV)
    shared = a[1]["content"].split("Requirement:")[0]
    assert shared == b[1]["content"].split("Requirement:")[0]
    assert CV in shared


def test_the_application_still_puts_the_requirement_first() -> None:
    messages = requirement_match.each_messages(requirement("Python"), CV)
    text = messages[1]["content"]
    assert text.index("Requirement:") < text.index(CV)


def test_the_two_orders_hold_the_same_words() -> None:
    mine = prefix_reuse.cv_first_messages(requirement("Python"), CV)
    theirs = requirement_match.each_messages(requirement("Python"), CV)
    assert sorted(mine[1]["content"].split()) == sorted(
        theirs[1]["content"].split()
    )
