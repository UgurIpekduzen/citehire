import json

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
