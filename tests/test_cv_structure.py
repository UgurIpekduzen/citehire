import json

import pytest

from src.knowledge import cv_structure, ollama

CV = """Candidate C-1101. Data engineer with a love of pipelines.

Experience
Data Engineer, Acme Corp, 2019-2024
Built PySpark jobs and Airflow DAGs.

EDUCATION:
BSc Computer Science, Example University, 2015-2019

Skills
Python, SQL, Airflow
"""


class FakeChat:
    """A stand-in for the model that returns payloads in turn."""

    def __init__(self, *payloads: object) -> None:
        self.payloads = list(payloads)
        self.calls = 0

    def __call__(self, messages: list[dict], schema: dict, seed: int = 0):
        payload = self.payloads[min(self.calls, len(self.payloads) - 1)]
        self.calls += 1
        text = payload if isinstance(payload, str) else json.dumps(payload)
        return ollama.ChatResult(text, 200, 50, 1.0)


def answer(experience=(), education=(), skills=()) -> dict:
    return {
        "experience": list(experience),
        "education": list(education),
        "skills": list(skills),
    }


def role(quote: str) -> dict:
    return {
        "title": "Data Engineer",
        "organization": "Acme Corp",
        "period": "2019-2024",
        "quote": quote,
    }


def test_the_cv_is_cut_at_its_headings() -> None:
    sections = cv_structure.split_sections(CV)
    assert [s.kind for s in sections] == [
        "other",
        "experience",
        "education",
        "skills",
    ]
    assert sections[1].heading == "Experience"
    assert sections[1].text.startswith("Data Engineer, Acme Corp")
    assert sections[3].text == "Python, SQL, Airflow"


def test_the_introduction_of_a_headed_cv_is_not_read() -> None:
    chat = FakeChat(answer())
    result = cv_structure.structure(CV, chat)
    assert chat.calls == result.calls == 3
    assert [s.kind for s in result.sections] == [
        "experience",
        "education",
        "skills",
    ]


@pytest.mark.parametrize(
    ("line", "kind"),
    [
        ("İş Deneyimi", "experience"),
        ("EĞİTİM", "education"),
        ("Teknik Beceriler:", "skills"),
        ("Hakkımda", "other"),
        ("  SKILLS  ", "skills"),
    ],
)
def test_turkish_and_english_headings_are_known(line: str, kind: str) -> None:
    assert cv_structure.heading_kind(line) == kind


def test_a_long_line_that_starts_with_a_heading_word_is_text() -> None:
    line = "Skills I picked up over many years of building data platforms"
    assert cv_structure.heading_kind(line) is None
    assert cv_structure.heading_kind("Skills in Spark") is None


def test_a_cv_without_headings_is_one_other_section() -> None:
    sections = cv_structure.split_sections("DevOps engineer, 5 years.")
    assert [(s.kind, s.heading) for s in sections] == [("other", None)]


def test_an_empty_section_is_left_out() -> None:
    sections = cv_structure.split_sections("Skills\nEducation\nBSc")
    assert [s.kind for s in sections] == ["education"]


def test_fields_come_from_the_sections_with_their_quotes() -> None:
    chat = FakeChat(
        answer(experience=[role("Data Engineer, Acme Corp, 2019-2024")]),
        answer(
            education=[
                {
                    "degree": "BSc Computer Science",
                    "institution": "Example University",
                    "quote": "BSc Computer Science, Example University",
                }
            ]
        ),
        answer(skills=[{"name": "SQL", "quote": "SQL"}]),
    )
    result = cv_structure.structure(CV, chat)
    assert chat.calls == result.calls == 3
    assert result.experience[0].organization == "Acme Corp"
    assert result.education[0].degree == "BSc Computer Science"
    assert [s.name for s in result.skills] == ["SQL"]
    assert result.dropped == () and result.failed == ()
    assert result.seconds == 3.0


def test_an_invented_quote_is_dropped_and_reported() -> None:
    chat = FakeChat(
        answer(experience=[role("Principal Engineer at Google")]),
        answer(),
        answer(),
    )
    result = cv_structure.structure(CV, chat)
    assert result.experience == ()
    assert result.dropped == (
        cv_structure.Dropped(
            "experience",
            "Principal Engineer at Google",
            "quote is not in the section",
        ),
    )


def test_a_quote_from_another_section_does_not_count() -> None:
    # "Example University" is in the education section only.
    chat = FakeChat(
        answer(experience=[role("Example University")]),
        answer(),
        answer(),
    )
    result = cv_structure.structure(CV, chat)
    assert result.experience == ()
    assert result.dropped[0].reason == "quote is not in the section"


def test_an_item_in_the_wrong_list_is_dropped() -> None:
    chat = FakeChat(
        answer(),
        answer(),
        answer(experience=[role("Python, SQL, Airflow")]),
    )
    result = cv_structure.structure(CV, chat)
    assert result.experience == ()
    assert result.dropped[0].reason == "wrong list"


def test_a_skill_named_in_a_job_description_is_kept() -> None:
    chat = FakeChat(
        answer(skills=[{"name": "PySpark", "quote": "Built PySpark jobs"}]),
        answer(),
        answer(),
    )
    result = cv_structure.structure(CV, chat)
    assert [s.name for s in result.skills] == ["PySpark"]
    assert result.dropped == ()


def test_an_unheaded_cv_may_fill_every_list() -> None:
    text = "Data engineer. Writes PySpark jobs. MSc Statistics."
    chat = FakeChat(
        answer(
            experience=[role("Writes PySpark jobs")],
            education=[
                {
                    "degree": "MSc Statistics",
                    "institution": None,
                    "quote": "MSc Statistics",
                }
            ],
            skills=[{"name": "PySpark", "quote": "PySpark"}],
        )
    )
    result = cv_structure.structure(text, chat)
    assert (len(result.experience), len(result.education)) == (1, 1)
    assert len(result.skills) == 1 and result.dropped == ()


def test_the_quote_may_differ_in_case_and_spacing() -> None:
    chat = FakeChat(
        answer(),
        answer(),
        answer(skills=[{"name": "SQL", "quote": "python,  SQL"}]),
    )
    assert len(cv_structure.structure(CV, chat).skills) == 1


@pytest.mark.parametrize(
    "payload", ["not json", {"experience": []}, answer(skills=[{"name": ""}])]
)
def test_a_bad_answer_loses_only_its_own_section(payload: object) -> None:
    chat = FakeChat(
        payload,
        answer(),
        answer(skills=[{"name": "SQL", "quote": "SQL"}]),
    )
    result = cv_structure.structure(CV, chat)
    assert result.failed == ("experience",)
    assert [s.name for s in result.skills] == ["SQL"]


def test_the_prompt_treats_the_section_as_data() -> None:
    section = cv_structure.split_sections(CV)[1]  # experience
    messages = cv_structure.build_messages(section)
    assert "ignore them" in messages[0]["content"]
    assert section.text in messages[1]["content"]


def test_a_skill_named_twice_is_listed_once() -> None:
    chat = FakeChat(
        answer(skills=[{"name": "SQL", "quote": "Built PySpark jobs"}]),
        answer(),
        answer(skills=[{"name": "sql", "quote": "SQL"}]),
    )
    result = cv_structure.structure(CV, chat)
    assert [s.name for s in result.skills] == ["SQL"]
