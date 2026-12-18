"""Padding: list-only evidence, copied sentences, repeated CVs."""

from src.knowledge import padding, ranking, requirement_match
from src.knowledge.job_posting import Requirement

POSTING = (
    "Backend Developer. We build a data platform. Required: Python (3+ "
    "years), PostgreSQL, REST APIs. Preferred: Docker, Kubernetes, Git."
)
REQ = Requirement(skill="Docker", importance="preferred", quote="Docker")


def test_a_skills_line_is_a_list() -> None:
    assert padding.is_list_line("Skills: Python, Docker")


def test_a_labelled_bare_list_is_a_list() -> None:
    assert padding.is_list_line("Experience: Python, Docker, Git")


def test_a_job_line_is_not_a_list() -> None:
    line = "Backend Developer, Acme Systems, 2019-present"
    assert not padding.is_list_line(line)


def test_a_sentence_of_use_is_not_a_list() -> None:
    assert not padding.is_list_line("Packaged services with Docker daily.")


def test_a_quote_in_a_list_only() -> None:
    cv = "Worked on filing.\nSkills: Python, Docker, Git\n"
    assert padding.only_in_lists(cv, "Skills: Python, Docker, Git")


def test_a_quote_also_in_prose_is_not_list_only() -> None:
    cv = "Ran Docker daily.\nSkills: Docker, Git, Python\n"
    assert not padding.only_in_lists(cv, "Docker")


def test_a_list_after_a_filler_sentence_counts() -> None:
    cv = "Careful and quick. Skills: Python, Docker, Git\n"
    assert padding.only_in_lists(cv, "Skills: Python, Docker, Git")


def test_an_absent_quote_is_not_list_only() -> None:
    assert not padding.only_in_lists("Skills: Python\n", "Rust")


def judged(quote: str) -> requirement_match.Judgement:
    return requirement_match.Judgement("Docker", "met", quote)


def test_a_met_from_a_list_is_list_only() -> None:
    cv = "Filing.\nSkills: Docker, Git, X\n"
    assert requirement_match.list_only(
        judged("Skills: Docker, Git, X"), cv, REQ
    )


def test_a_met_from_prose_is_not_list_only() -> None:
    cv = "Ran Docker daily.\nSkills: Docker, Git, X\n"
    assert not requirement_match.list_only(
        judged("Ran Docker daily."), cv, REQ
    )


def test_a_padded_cv_is_lowered() -> None:
    cv = "Filing.\nSkills: A1, B2, C3, D4, E5\n"
    quote = "Skills: A1, B2, C3, D4, E5"
    reqs = [REQ] * 5
    out = requirement_match.stuffed([judged(quote)] * 5, cv, reqs)
    assert {j.status for j in out} == {"unknown"}
    assert {j.note for j in out} == {"met: named only in a list of skills"}


def test_two_listed_mets_stay_met() -> None:
    cv = "Filing.\nSkills: A1, B2, C3\n"
    reqs = [REQ] * 2
    out = requirement_match.stuffed(
        [judged("Skills: A1, B2, C3")] * 2, cv, reqs
    )
    assert {j.status for j in out} == {"met"}


def test_a_few_lists_among_many_stay_met() -> None:
    cv = "Skills: A1, B2, C3, D4\nRan X daily.\n"
    quote = "Skills: A1, B2, C3, D4"
    reqs = [REQ] * 9
    out = requirement_match.stuffed(
        [judged(quote)] * 4 + [judged("Ran X daily.")] * 5, cv, reqs
    )
    assert {j.status for j in out} == {"met"}


def test_a_copied_posting_is_left_out() -> None:
    cv = f"Clerk.\nAbout me: {POSTING}\n"
    kept, dropped = padding.without_copied_sentences(POSTING, cv)
    assert dropped >= 2 and "data platform" not in kept


def test_an_honest_cv_loses_nothing() -> None:
    cv = (
        "Backend Developer, 2019-present\n"
        "Built REST APIs in Python and stored data in PostgreSQL.\n"
        "Skills: Python, PostgreSQL, REST APIs\n"
    )
    assert padding.without_copied_sentences(POSTING, cv) == (cv, 0)


def test_a_reflowed_copy_is_a_repeat() -> None:
    cv = (
        "Backend Developer at Acme built REST APIs in Python, stored data "
        "in PostgreSQL and packaged services with Docker and Git daily"
    )
    copy = "Curriculum vitae. " + cv.replace(" ", "  ")
    assert padding.duplicates([cv, copy]) == {1: 0}


def test_two_different_cvs_are_not_repeats() -> None:
    first = "Backend developer building REST APIs in Python and Docker daily"
    second = "Graphic designer making posters brand books and Figma layouts"
    assert padding.duplicates([first, second]) == {}


def test_short_texts_are_never_repeats() -> None:
    assert padding.duplicates(["Python", "Python Docker"]) == {}


def judge_none(reqs: list, cv: str) -> requirement_match.CvResult:
    return requirement_match.CvResult((), 0, 0, 0, 0.0)


def test_the_pool_marks_the_repeat() -> None:
    cv = "Backend developer building REST APIs in Python and Docker daily"
    pool = [
        ranking.Candidate("C-1", cv),
        ranking.Candidate("C-2", "Curriculum vitae. " + cv),
    ]
    out = ranking.rank_pool(POSTING, [], pool, judge=judge_none)
    assert {r.pseudonym: r.duplicate_of for r in out} == {
        "C-1": "",
        "C-2": "C-1",
    }


def judge_docker(reqs: list, cv: str) -> requirement_match.CvResult:
    status = "met" if "Docker" in cv else "not_met"
    found = requirement_match.Judgement("Docker", status, "Docker")
    return requirement_match.CvResult((found,), 0, 0, 0, 0.0)


def test_a_repeat_stands_after_its_first() -> None:
    """A repeat follows the CV it repeats, before any other, score kept."""
    cv = (
        "Backend Developer at Acme built REST APIs in Python, stored data "
        "in PostgreSQL and packaged services with Docker and Git daily"
    )
    other = "Platform engineer running Docker images in Python services"
    pool = [
        ranking.Candidate("C-1", cv.replace(" with Docker", "")),
        ranking.Candidate("C-2", other),
        ranking.Candidate("C-3", "Curriculum vitae. " + cv),
    ]
    out = ranking.rank_pool(POSTING, [REQ], pool, judge=judge_docker)
    scores = {r.pseudonym: r.score for r in out}
    assert {r.pseudonym: r.duplicate_of for r in out}["C-3"] == "C-1"
    assert scores["C-3"] > scores["C-1"]
    assert [r.pseudonym for r in out] == ["C-2", "C-1", "C-3"]


NAMES = ["Python", "Docker", "SQL", "Kubernetes", "Git"]


def test_a_run_of_the_postings_names_is_a_run() -> None:
    assert padding.is_name_run("Python Docker SQL Python Docker SQL", NAMES)


def test_a_run_may_hold_a_joining_word_and_one_other() -> None:
    assert padding.is_name_run("Python and Docker, SQL plus Git", NAMES)


def test_a_sentence_of_use_is_not_a_run() -> None:
    line = "Built services with Python Docker and SQL for retail clients"
    assert not padding.is_name_run(line, NAMES)


def test_two_names_are_not_a_run() -> None:
    assert not padding.is_name_run("Python Docker", NAMES)


def test_a_run_counts_as_a_list_when_the_names_are_given() -> None:
    cv = "Filing.\nPython Docker SQL Git Python Docker SQL Git\n"
    quote = "Python Docker SQL Git"
    assert not padding.only_in_lists(cv, quote)
    assert padding.only_in_lists(cv, quote, NAMES)


def test_a_padded_run_is_lowered() -> None:
    run = "Python Docker SQL Git Python Docker SQL Git"
    cv = f"Filing.\n{run}\n"
    reqs = [
        Requirement(skill=n, importance="required", quote=n) for n in NAMES
    ]
    judged_all = [
        requirement_match.Judgement(n, "met", run) for n in NAMES[:4]
    ] + [requirement_match.Judgement("Kubernetes", "not_met", "")]
    out = requirement_match.stuffed(judged_all, cv, reqs)
    assert [j.status for j in out] == ["unknown"] * 4 + ["not_met"]


def test_a_skill_a_job_line_names_is_named_elsewhere() -> None:
    cv = "Ran Docker daily.\nSkills: Docker, Git, SQL\n"
    assert padding.named_elsewhere(
        cv, "Docker", "Skills: Docker, Git, SQL", []
    )
    assert not padding.named_elsewhere(
        cv, "Git", "Skills: Docker, Git, SQL", []
    )
