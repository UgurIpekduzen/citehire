import json
from pathlib import Path

import pytest
from fastmcp.exceptions import ToolError

from src.knowledge import job_posting, ollama, requirement_match
from src.knowledge.job_posting import Requirement
from src.tools.toolbox import Toolbox
from src.tools.workspace import Workspace, WorkspaceError

PYTHON = Requirement(
    skill="Python", importance="required", min_years=3, quote="Python, 3 years"
)
RUST = Requirement(skill="Rust", importance="preferred", quote="Rust")
POSTING = "Need Python, 3 years. Rust is a plus."
CVS = {
    "C-1": "Python developer, 5 years.",
    "C-2": "Python and Rust developer, 4 years.",
    "C-3": "Accountant, 8 years.",
}


class FakeExtractor:
    """Returns a fixed extraction and counts the calls."""

    def __init__(self, excluded: tuple = ()) -> None:
        self.calls = 0
        self.excluded = excluded

    def __call__(self, posting: str) -> job_posting.Extraction:
        self.calls += 1
        return job_posting.Extraction(
            "Backend developer",
            (PYTHON, RUST),
            self.excluded,
            (),
            100,
            20,
            1.0,
        )


class FakeJudge:
    """Says met with a quote when the skill is in the CV, else unknown."""

    def __init__(self) -> None:
        self.calls = 0

    def __call__(
        self, requirements: list[Requirement], cv: str
    ) -> requirement_match.CvResult:
        self.calls += 1
        judgements = tuple(
            requirement_match.Judgement(r.skill, "met", r.skill)
            if r.skill in cv
            else requirement_match.Judgement(r.skill, "unknown", "")
            for r in requirements
        )
        return requirement_match.CvResult(
            judgements, len(requirements), 1, 1, 1
        )


class BrokenModel:
    """Fails like an unreachable model server."""

    def __call__(self, *args: object) -> None:
        raise ollama.OllamaError("the model server did not answer")


def box(**kwargs: object) -> tuple[Toolbox, FakeExtractor, FakeJudge]:
    extractor = kwargs.get("extractor") or FakeExtractor()
    judge = kwargs.get("judge") or FakeJudge()
    workspace = Workspace({"P-1": POSTING}, dict(CVS))
    return Toolbox(workspace, extractor, judge), extractor, judge


def test_the_candidates_are_listed_in_the_order_they_were_added() -> None:
    assert box()[0].list_candidates() == ["C-1", "C-2", "C-3"]


def test_requirements_come_with_quotes_and_are_asked_once() -> None:
    toolbox, extractor, _ = box()
    first = toolbox.get_requirements("P-1")
    again = toolbox.get_requirements("P-1")
    assert first == again and extractor.calls == 1
    assert first["title"] == "Backend developer"
    assert first["requirements"][0] == {
        "skill": "Python",
        "importance": "required",
        "group": None,
        "min_years": 3,
        "quote": "Python, 3 years",
    }


def test_a_protected_requirement_is_counted_not_shown() -> None:
    secret = Requirement(
        skill="Young team", importance="required", quote="aged under 30"
    )
    extractor = FakeExtractor((job_posting.Excluded(secret, ("age",)),))
    toolbox, _, _ = box(extractor=extractor)
    answer = toolbox.get_requirements("P-1")
    assert answer["excluded_count"] == 1
    assert "aged under 30" not in json.dumps(answer)


def test_an_unknown_id_is_a_clear_tool_error() -> None:
    toolbox, _, _ = box()
    for call in (
        lambda: toolbox.get_requirements("P-9"),
        lambda: toolbox.get_cv("C-9"),
        lambda: toolbox.judge_candidate("P-1", "C-9"),
        lambda: toolbox.judge_candidate("P-9", "C-1"),
        lambda: toolbox.rank_candidates("P-9"),
    ):
        with pytest.raises(ToolError, match="unknown"):
            call()


def test_a_cv_is_read_by_its_pseudonym() -> None:
    got = box()[0].get_cv("C-2")
    assert got["pseudonym"] == "C-2" and got["content"] == CVS["C-2"]


def test_a_cv_comes_with_the_years_it_shows() -> None:
    got = box()[0].get_cv("C-2")
    assert "Counted by the program from the CV: 4 years" in got["years"]


def test_a_candidate_is_judged_with_quotes_and_asked_once() -> None:
    toolbox, _, judge = box()
    first = toolbox.judge_candidate("P-1", "C-2")
    toolbox.judge_candidate("P-1", "C-2")
    assert judge.calls == 1
    assert first["judgements"] == [
        {
            "skill": "Python",
            "importance": "required",
            "group": None,
            "status": "met",
            "quote": "Python",
            "note": "",
        },
        {
            "skill": "Rust",
            "importance": "preferred",
            "group": None,
            "status": "met",
            "quote": "Rust",
            "note": "",
        },
    ]


def test_the_ranking_is_sorted_and_counts_the_statuses() -> None:
    toolbox, _, _ = box()
    ranking = toolbox.rank_candidates("P-1")["ranking"]
    assert [r["pseudonym"] for r in ranking] == ["C-2", "C-1", "C-3"]
    assert [r["rank"] for r in ranking] == [1, 2, 3]
    assert ranking[0]["met"] == 2 and ranking[2]["unknown"] == 2
    assert ranking[0]["score"] > ranking[1]["score"] > ranking[2]["score"]


def test_a_repeated_cv_shares_the_rank_of_its_first() -> None:
    """The tool numbers people, as the interface: a CV sent twice holds
    one place, and the card counts the pool without the repeat."""
    long_cv = (
        "Python developer for five years, building services and tests "
        "for a payments team in a small company."
    )
    cvs = {"C-1": long_cv, "C-2": "Accountant, 8 years.", "C-3": long_cv}
    workspace = Workspace({"P-1": POSTING}, cvs)
    toolbox = Toolbox(workspace, FakeExtractor(), FakeJudge())
    ranking = toolbox.rank_candidates("P-1")["ranking"]
    assert [(r["pseudonym"], r["rank"]) for r in ranking] == [
        ("C-1", 1),
        ("C-3", 1),
        ("C-2", 2),
    ]
    card = toolbox.candidate_card("P-1", "C-2")
    assert (card["rank"], card["pool_size"]) == (2, 2)


def test_the_ranking_does_not_judge_again_what_was_judged() -> None:
    toolbox, _, judge = box()
    toolbox.judge_candidate("P-1", "C-1")
    toolbox.rank_candidates("P-1")
    toolbox.rank_candidates("P-1")
    assert judge.calls == 3


def test_the_ranking_answer_holds_no_quotes() -> None:
    answer = box()[0].rank_candidates("P-1")
    assert "quote" not in json.dumps(answer)


def test_a_model_that_does_not_answer_is_a_tool_error() -> None:
    toolbox, _, _ = box(extractor=BrokenModel())
    with pytest.raises(ToolError, match="could not be extracted"):
        toolbox.get_requirements("P-1")
    toolbox, _, _ = box(judge=BrokenModel())
    with pytest.raises(ToolError, match="could not be judged"):
        toolbox.judge_candidate("P-1", "C-1")
    with pytest.raises(ToolError, match="could not be ranked"):
        toolbox.rank_candidates("P-1")


def test_a_workspace_goes_through_a_file_and_back(tmp_path: Path) -> None:
    path = tmp_path / "workspace.json"
    original = Workspace({"P-1": POSTING}, dict(CVS))
    original.write(path)
    again = Workspace.read(path)
    assert again.postings == original.postings and again.cvs == original.cvs


@pytest.mark.parametrize(
    "content",
    [
        "not json",
        "[]",
        '{"postings": {}}',
        '{"postings": {}, "cvs": {"C-1": 3}}',
    ],
)
def test_a_bad_workspace_file_is_refused(tmp_path: Path, content: str) -> None:
    path = tmp_path / "workspace.json"
    path.write_text(content, encoding="utf-8")
    with pytest.raises(WorkspaceError):
        Workspace.read(path)


def test_a_missing_workspace_file_is_refused(tmp_path: Path) -> None:
    with pytest.raises(WorkspaceError, match="cannot be read"):
        Workspace.read(tmp_path / "none.json")
