from src.knowledge import bm25

POSTING = "We need Kubernetes and Terraform for our cloud pipelines."
CVS = [
    "Runs Kubernetes clusters and manages Terraform modules.",
    "Graphic designer: branding, print layout and Figma prototypes.",
    "Backend developer in Python and Django.",
]


def test_the_cv_that_shares_the_posting_terms_scores_highest() -> None:
    scores = bm25.score(POSTING, CVS)
    assert scores[0] > scores[1] and scores[0] > scores[2]


def test_one_score_per_cv_in_the_given_order() -> None:
    assert len(bm25.score(POSTING, CVS)) == len(CVS)
    assert bm25.score(POSTING, []) == []


def test_word_forms_are_matched_by_the_stemmer() -> None:
    cvs = ["Built deployment pipeline for services.", "Designed posters."]
    scores = bm25.score("deploying pipelines", cvs)
    assert scores[0] > scores[1]


def test_a_cv_without_shared_words_scores_zero() -> None:
    assert bm25.score(POSTING, CVS)[1] == 0.0


def test_a_posting_with_only_unknown_words_gives_all_zeros() -> None:
    assert bm25.score("quantum chromodynamics", CVS) == [0.0, 0.0, 0.0]


def test_equivalent_names_are_not_matched_which_is_the_baseline_limit() -> (
    None
):
    # The gap the later steps are meant to close (Postgres, PostgreSQL).
    cvs = ["Designed Postgres schemas.", "Designed posters."]
    scores = bm25.score("PostgreSQL experience", cvs)
    assert scores == [0.0, 0.0]


def test_a_posting_without_usable_words_gives_all_zeros() -> None:
    # bm25s fails on an empty query; the ranking must not.
    assert bm25.score("a", CVS) == [0.0, 0.0, 0.0]
    assert bm25.score("", CVS) == [0.0, 0.0, 0.0]
