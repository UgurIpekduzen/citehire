import pytest

from src.knowledge import ranking, requirement_match
from src.knowledge.job_posting import Requirement
from src.knowledge.ranking import Candidate, Weights

PYTHON = Requirement(skill="Python", importance="required", quote="Python")
SQL = Requirement(skill="SQL", importance="required", quote="SQL")
TERRAFORM = Requirement(
    skill="Terraform", importance="preferred", quote="Terraform"
)
REQS = [PYTHON, SQL, TERRAFORM]


def judgement(skill: str, status: str) -> requirement_match.Judgement:
    return requirement_match.Judgement(
        skill, status, "quote" if status != "unknown" else ""
    )


class ScriptedJudge:
    """A stand-in judge that returns fixed statuses per CV text."""

    def __init__(self, statuses: dict[str, tuple[str, ...]]) -> None:
        self.statuses = statuses
        self.calls = 0

    def __call__(self, requirements: list[Requirement], cv: str):
        self.calls += 1
        judgements = tuple(
            judgement(r.skill, s)
            for r, s in zip(requirements, self.statuses[cv], strict=True)
        )
        return requirement_match.CvResult(judgements, 1, 10, 5, 0.1)


def test_coverage_weighs_required_over_preferred() -> None:
    weights = Weights()
    all_met = tuple(judgement(r.skill, "met") for r in REQS)
    assert ranking.coverage(REQS, all_met, weights) == pytest.approx(1.0)
    only_preferred = (
        judgement("Python", "unknown"),
        judgement("SQL", "unknown"),
        judgement("Terraform", "met"),
    )
    assert ranking.coverage(REQS, only_preferred, weights) == pytest.approx(
        1 / 5
    )


def test_partial_counts_less_than_met_and_unknown_counts_nothing() -> None:
    weights = Weights(partial=0.25)
    half = (judgement("Python", "partial"),) * 1
    one = [PYTHON]
    assert ranking.coverage(one, half, weights) == pytest.approx(0.25)
    none = (judgement("Python", "unknown"),)
    assert ranking.coverage(one, none, weights) == 0.0


def test_no_requirements_give_zero() -> None:
    assert ranking.coverage([], (), Weights()) == 0.0


def test_the_pool_comes_back_sorted_best_first() -> None:
    pool = [
        Candidate("C-A", "cv a"),
        Candidate("C-B", "cv b"),
        Candidate("C-C", "cv c"),
    ]
    judge = ScriptedJudge(
        {
            "cv a": ("partial", "unknown", "unknown"),
            "cv b": ("met", "met", "met"),
            "cv c": ("met", "met", "unknown"),
        }
    )
    ranked = ranking.rank_pool("posting", REQS, pool, judge)
    assert [r.pseudonym for r in ranked] == ["C-B", "C-C", "C-A"]
    assert ranked[0].score > ranked[1].score > ranked[2].score
    assert judge.calls == 3


def test_every_ranked_candidate_carries_its_judgements() -> None:
    pool = [Candidate("C-A", "cv a")]
    judge = ScriptedJudge({"cv a": ("met", "unknown", "partial")})
    ranked = ranking.rank_pool("posting", REQS, pool, judge)[0]
    assert [j.status for j in ranked.judgements] == [
        "met",
        "unknown",
        "partial",
    ]
    assert ranked.judgements[0].quote == "quote"


def test_equal_scores_keep_the_given_order() -> None:
    pool = [Candidate("C-1", "cv x"), Candidate("C-2", "cv x")]
    judge = ScriptedJudge({"cv x": ("met", "met", "met")})
    ranked = ranking.rank_pool("posting", REQS, pool, judge)
    assert [r.pseudonym for r in ranked] == ["C-1", "C-2"]


def test_the_same_judgements_always_give_the_same_order() -> None:
    pool = [Candidate(f"C-{i}", f"cv {i}") for i in range(4)]
    table = {f"cv {i}": ("met", "partial", "unknown") for i in range(4)}
    table["cv 2"] = ("met", "met", "met")
    first = ranking.rank_pool("p", REQS, pool, ScriptedJudge(table))
    second = ranking.rank_pool("p", REQS, pool, ScriptedJudge(table))
    assert first == second


def test_similarity_is_scaled_to_the_best_cv_of_the_pool() -> None:
    posting = "Python and SQL pipelines"
    scaled = ranking.similarities(
        posting, ["Python SQL pipelines", "Graphic design", "Python"]
    )
    assert max(scaled) == pytest.approx(1.0)
    assert scaled[1] == 0.0
    assert ranking.similarities(posting, ["nothing", "here"]) == [0.0, 0.0]


def test_the_similarity_share_can_reorder_equal_coverage() -> None:
    pool = [
        Candidate("C-far", "Graphic design and branding"),
        Candidate("C-near", "Python and SQL pipelines"),
    ]
    same = {c.content: ("met", "met", "met") for c in pool}
    weights = Weights(similarity=0.5)
    ranked = ranking.rank_pool(
        "Python and SQL pipelines", REQS, pool, ScriptedJudge(same), weights
    )
    assert [r.pseudonym for r in ranked] == ["C-near", "C-far"]
    assert ranked[0].score > ranked[1].score


def test_the_choice_rule_keeps_the_plain_weights_when_the_gain_is_small() -> (
    None
):
    from eval import run_ranking

    other = Weights(partial=0.25, similarity=0.25)
    close = {run_ranking.PLAIN: 0.95, other: 0.96}
    assert run_ranking.choose(close) == run_ranking.PLAIN
    far = {run_ranking.PLAIN: 0.90, other: 0.96}
    assert run_ranking.choose(far) == other


def test_the_cached_judge_asks_the_model_once_per_cv(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from eval import run_ranking

    judge = ScriptedJudge({"cv a": ("met", "met", "met")})
    monkeypatch.setattr(requirement_match, "judge_each", judge)
    cached = run_ranking.CachedJudge()
    first = cached(REQS, "cv a")
    second = cached(REQS, "cv a")
    assert first is second and judge.calls == 1
