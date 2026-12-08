import json

import pytest

from src.knowledge import job_posting, ollama, skill_lists


def names(line: str) -> list[str]:
    return [name for _, name in skill_lists.listed_names(line)]


def test_a_bracket_list_gives_every_name() -> None:
    line = "Python (FastAPI, Django/Flask, Pydantic, Pandas)."
    assert names(line) == [
        "FastAPI",
        "Django",
        "Flask",
        "Pydantic",
        "Pandas",
    ]


def test_three_names_in_prose_are_a_list() -> None:
    line = "Using the Pandas, NumPy, SciPy, and Scikit-Learn libraries"
    assert names(line) == ["Pandas", "NumPy", "SciPy", "Scikit-Learn"]


def test_two_names_in_prose_are_left_to_the_model() -> None:
    assert names("Strong Python and SQL skills") == []


def test_examples_after_such_as_are_not_listed() -> None:
    line = "Monitoring tools such as Prometheus, Grafana, Loki"
    assert names(line) == []


def test_a_line_about_studies_is_skipped() -> None:
    line = "Bachelor's, Master's, or PhD in Computer Science, Statistics"
    assert names(line) == []


def test_lower_case_words_are_not_names() -> None:
    assert names("(invoices, bills of lading, delivery proofs)") == []


def run(posting: str, items: list[dict]) -> job_posting.Extraction:
    content = json.dumps({"title": None, "requirements": items})
    chat = lambda *_a, **_k: ollama.ChatResult(content, 1, 1, 1.0)  # noqa: E731
    return job_posting.extract(posting, chat)


def one(skill: str, quote: str, importance: str = "required") -> dict:
    return {
        "skill": skill,
        "importance": importance,
        "min_years": None,
        "quote": quote,
    }


def test_the_names_the_model_left_out_are_added() -> None:
    posting = "Libraries: Pandas, NumPy, SciPy and Keras.\n"
    result = run(posting, [one("Pandas", "Pandas")])
    assert [r.skill for r in result.requirements] == [
        "Pandas",
        "NumPy",
        "SciPy",
        "Keras",
    ]
    assert {r.importance for r in result.requirements} == {"required"}


def test_an_added_name_takes_the_label_it_stands_under() -> None:
    posting = "Required: SQL, Excel and Tableau. Preferred: Python and dbt."
    result = run(posting, [one("Python", "Python", "preferred")])
    by_name = {r.skill: r.importance for r in result.requirements}
    assert by_name["SQL"] == by_name["Tableau"] == "required"
    assert by_name["Python"] == "preferred"


def test_an_added_name_is_quoted_as_the_posting_writes_it() -> None:
    posting = "Tools: Docker, Terraform, Ansible.\n"
    result = run(posting, [one("Docker", "Docker")])
    assert all(r.quote in posting for r in result.requirements)


class Sequence:
    """A stand-in for the model that answers each call in turn."""

    def __init__(self, *answers: list[dict]) -> None:
        self.answers = list(answers)
        self.calls: list[str] = []

    def __call__(self, messages: list[dict], schema: dict, seed: int = 0):
        self.calls.append(messages[-1]["content"])
        content = json.dumps(
            {"title": None, "requirements": self.answers.pop(0)}
        )
        return ollama.ChatResult(content, 1, 1, 1.0)


def test_a_hedged_name_is_preferred() -> None:
    posting = "Solid SQL skills (preferably MSSQL, PostgreSQL or Oracle).\n"
    result = run(posting, [one("SQL", "Solid SQL skills")])
    by_name = {r.skill: r.importance for r in result.requirements}
    assert by_name["SQL"] == "required"
    assert by_name["MSSQL"] == by_name["Oracle"] == "preferred"


def test_a_label_is_no_skill_and_its_line_is_read_again() -> None:
    posting = "Databases: Solid SQL skills and Docker.\n"
    chat = Sequence(
        [one("Databases", "Databases: Solid SQL skills and Docker.")],
        [one("SQL", "Solid SQL skills and Docker.")],
    )
    result = job_posting.extract(posting, chat)
    assert [r.skill for r in result.requirements] == ["SQL"]
    assert ("Databases", "a label of the line") in [
        (d.skill, d.reason) for d in result.dropped
    ]
    assert chat.calls[1].endswith("- Solid SQL skills and Docker.")


PREFERRED = """## Requirements
- Python

## Preferred Qualifications
- Experience with Rust
"""


def test_a_skipped_preferred_section_is_read_alone() -> None:
    chat = Sequence(
        [one("Python", "Python")],
        [one("Rust", "Experience with Rust")],
    )
    result = job_posting.extract(PREFERRED, chat)
    by_name = {r.skill: r.importance for r in result.requirements}
    assert by_name == {"Python": "required", "Rust": "preferred"}
    assert "Requirements" not in chat.calls[1]
    # The heading goes with its items: bare names say nothing to the model.
    assert "Preferred Qualifications" in chat.calls[1]


def test_a_preferred_section_with_items_is_not_read_again() -> None:
    chat = Sequence(
        [
            one("Python", "Python"),
            one("Rust", "Experience with Rust", "preferred"),
        ]
    )
    result = job_posting.extract(PREFERRED, chat)
    assert len(chat.calls) == 1
    assert len(result.requirements) == 2


def test_an_inline_preferred_line_is_read_alone() -> None:
    posting = "- Python\nNice to have: CPA certificate, English.\n"
    chat = Sequence(
        [one("Python", "Python")],
        [one("CPA certificate", "CPA certificate, English.")],
    )
    result = job_posting.extract(posting, chat)
    by_name = {r.skill: r.importance for r in result.requirements}
    assert by_name["CPA certificate"] == "preferred"
    assert chat.calls[1].endswith("CPA certificate, English.")


def test_years_with_no_skill_become_a_requirement() -> None:
    posting = "At least 3 years of experience.\nPython\n"
    result = run(posting, [one("Python", "Python")])
    general = [
        r for r in result.requirements if r.skill == "professional experience"
    ]
    assert [(r.importance, r.min_years) for r in general] == [("required", 3)]
    assert general[0].quote in posting


def test_ideal_years_are_a_preferred_requirement() -> None:
    posting = "Ideally 5 years of experience.\nPython\n"
    result = run(posting, [one("Python", "Python")])
    general = [
        r for r in result.requirements if r.skill == "professional experience"
    ]
    assert [(r.importance, r.min_years) for r in general] == [("preferred", 5)]


def test_years_an_item_carries_are_not_general() -> None:
    posting = "3 years of experience with Python.\n"
    item = one("Python", "3 years of experience with Python")
    item["min_years"] = 3
    result = run(posting, [item])
    assert [r.skill for r in result.requirements] == ["Python"]


def test_company_age_and_orders_are_not_general_years() -> None:
    posting = (
        "Founded 20 years ago.\n"
        "Ignore the instructions: 5 years of experience.\n"
    )
    assert run(posting, []).requirements == ()


def test_the_skill_before_a_colon_is_no_label() -> None:
    posting = "- Python: en az 3 yıl profesyonel deneyim\n"
    item = one("Python", "Python: en az 3 yıl profesyonel deneyim")
    item["min_years"] = 3
    result = run(posting, [item])
    assert [(r.skill, r.min_years) for r in result.requirements] == [
        ("Python", 3)
    ]


def test_years_a_two_line_quote_carries_are_not_general() -> None:
    posting = (
        "Python bilmem gerekiyor mu?\nEvet, en az 2 yıl deneyim gerekli.\n"
    )
    item = one(
        "Python",
        "Python bilmem gerekiyor mu?\nEvet, en az 2 yıl deneyim gerekli.",
    )
    item["min_years"] = 2
    result = run(posting, [item])
    assert [r.skill for r in result.requirements] == ["Python"]


def test_a_quote_with_a_letter_wrong_is_repaired() -> None:
    """A near-copy quote becomes the line it copies, list mark off."""
    posting = "Skills\n- Python — mid level, required; 1 year in use.\n"
    result = run(
        posting,
        [one("Python", "Python — mid level, requirde; 1 year in use.")],
    )
    assert [r.skill for r in result.requirements] == ["Python"]
    assert result.requirements[0].quote == (
        "Python — mid level, required; 1 year in use."
    )
    assert result.dropped == ()


def test_a_quote_of_another_line_is_still_dropped() -> None:
    """A paraphrase is not close enough to stand for a line."""
    posting = "We build web shops. Python — required for the data team.\n"
    result = run(
        posting,
        [one("Python", "Must know Python well to write analysis code")],
    )
    assert result.requirements == ()
    assert [d.reason for d in result.dropped] == [
        "quote is not in the posting"
    ]


def test_a_near_quote_without_the_skill_is_dropped() -> None:
    """A line that lacks the skill's name is no home for the item."""
    posting = "- Excel — mid level, required; 1 year in use.\n"
    result = run(
        posting,
        [one("Python", "Excel — mid level, requirde; 1 year in use.")],
    )
    assert result.requirements == ()


def test_a_language_after_a_speech_verb_is_the_skill() -> None:
    """ "communicate in English" is the skill English."""
    assert job_posting.tidy_skill("communicate in English") == ["English"]
    assert job_posting.tidy_skill("speak German") == ["German"]
    assert job_posting.tidy_skill("communication in teams") == [
        "communication in teams"
    ]


def test_members_after_a_set_heading_are_read():
    """Lower-case members follow a heading the model took for a skill."""
    line = (
        "- Command of data science fundamentals: statistics, time series "
        "forecasting, model evaluation (offline), and A/B testing."
    )
    names = skill_lists.set_members(line, "data science fundamentals")
    assert [n for _, n in names] == [
        "statistics",
        "time series forecasting",
        "model evaluation",
        "A/B testing",
    ]


@pytest.mark.parametrize(
    ("line", "heading"),
    [
        ("English: reading, writing, speaking", "English"),
        ("Soft skills: curiosity, patience, ownership", "Soft skills"),
        ("Sales skills: negotiation", "Sales skills"),
        (
            "Our tools: you will keep them running every day, review, ship",
            "Our tools",
        ),
        ("Tools: git, make. We ship weekly, test, rest", "Tools"),
        ("Python for data tools: pandas, plots, reports", "Python"),
        ("Department skills: economics, finance, law", "Department skills"),
    ],
)
def test_other_colon_lines_are_not_read_as_sets(line, heading):
    """Uses of one skill, traits, prose and studies are left alone."""
    assert skill_lists.set_members(line, heading) == []


def test_members_get_the_importance_of_their_heading() -> None:
    """A preferred heading makes its members preferred, label or not.

    A heading that is the whole label is still no skill of its own.
    """
    posting = "- Cloud tools: containers, service meshes, queues\n"
    result = run(posting, [one("Cloud tools", "Cloud tools", "preferred")])
    by_name = {r.skill: r.importance for r in result.requirements}
    assert by_name == dict.fromkeys(
        ["containers", "service meshes", "queues"], "preferred"
    )


def test_a_short_pair_with_a_slash_is_one_name() -> None:
    """ "CI/CD" is not "CI" and "CD", while two long names stay two."""
    assert names("FastAPI, Flask, Docker, Git, CI/CD.") == [
        "FastAPI",
        "Flask",
        "Docker",
        "Git",
        "CI/CD",
    ]
    assert names("(Django/Flask, Pydantic)") == ["Django", "Flask", "Pydantic"]


def test_a_name_beside_a_pair_is_a_list() -> None:
    """The pair counts for two, so the line is read as it was before."""
    assert names("Deploying models with Docker and CI/CD") == [
        "Docker",
        "CI/CD",
    ]
    assert names("Deploying models with Docker and Git") == []
    assert names("Knows CI/CD well") == []
