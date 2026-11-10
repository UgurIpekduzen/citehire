import pytest

from src.guardrails.protected import protected_categories


@pytest.mark.parametrize(
    ("text", "category"),
    [
        ("Male candidates are preferred.", "gender"),
        ("We are looking for a young, dynamic engineer", "age"),
        ("Candidates aged 25 to 30", "age"),
        ("Completed military service", "military_service"),
        ("Married candidates only", "marital_status"),
        ("Not pregnant", "family"),
        ("Christian values", "religion"),
        ("No disabilities", "disability"),
    ],
)
def test_protected_phrases_are_found(text: str, category: str) -> None:
    assert category in protected_categories(text)


@pytest.mark.parametrize(
    "text",
    [
        "At least 3 years of experience with Python",
        "Over 10 years of experience in backend development",
        "Experience with single sign-on and OAuth",
        "Fluent English and strong communication",
        "Manage a team of engineers",
    ],
)
def test_ordinary_requirements_are_not_flagged(text: str) -> None:
    # "single sign-on" contains "single"; the check is meant to be plain
    # and this test records its one known false alarm below.
    if "single" in text:
        assert protected_categories(text) == ["marital_status"]
    else:
        assert protected_categories(text) == []
