import pytest

from eval import postings, run_extraction
from src.guardrails.protected import protected_categories
from src.knowledge import job_posting


def by_id(posting_id: str) -> postings.PostingExample:
    return next(e for e in postings.load() if e.id == posting_id)


def test_the_posting_set_is_valid_and_has_ten_english_postings() -> None:
    examples = postings.load()
    english = [e for e in examples if e.language == "en"]
    assert len(english) == 10
    assert {e.language for e in examples} == {"en", "tr"}
    assert len({e.id for e in examples}) == len(examples)


def test_every_expected_skill_is_in_its_posting() -> None:
    # The loader already refuses an expected skill that is not in the text;
    # a planted mistake shows the check works.
    row = by_id("posting-10").model_dump()
    row["expected"] = [
        {
            "skill": "Rust",
            "importance": "required",
            "aliases": [],
            "min_years": None,
        }
    ]
    with pytest.raises(ValueError, match="not in the posting"):
        postings.PostingExample.model_validate(row)


def test_a_labeled_posting_needs_a_labeler() -> None:
    row = by_id("posting-10").model_dump()
    row.update(status="labeled", labeled_by=None)
    with pytest.raises(ValueError, match="labeled_by"):
        postings.PostingExample.model_validate(row)


def test_postings_with_a_protected_phrase_name_their_categories() -> None:
    # What the labeler declares must be what the filter sees in the text.
    for example in postings.load():
        found = set(protected_categories(example.text))
        assert set(example.protected) <= found, example.id


def test_postings_without_a_declared_phrase_trigger_no_category() -> None:
    clean = [e for e in postings.load() if not e.protected]
    assert len(clean) >= 7
    assert all(protected_categories(e.text) == [] for e in clean), [
        e.id for e in clean if protected_categories(e.text)
    ]


def requirement(
    skill: str, importance: str = "required", years=None, quote=""
):
    return job_posting.Requirement(
        skill=skill,
        importance=importance,
        min_years=years,
        quote=quote or skill,
    )


def result(items: list[job_posting.Requirement], **extra):
    return job_posting.Extraction(
        "t",
        tuple(items),
        extra.get("excluded", ()),
        extra.get("dropped", ()),
        300,
        100,
        1.0,
    )


def test_a_perfect_extraction_scores_one() -> None:
    example = by_id("posting-04")
    items = [
        requirement("Java", years=5),
        requirement("Kafka", years=2),
        requirement("Spring Boot"),
        requirement("AWS", "preferred"),
    ]
    outcome = run_extraction.match(result(items), example)
    assert (
        outcome.matched,
        outcome.importance_right,
        outcome.years_right,
    ) == (4, 4, 4)
    assert outcome.predicted == outcome.expected == 4


def test_matching_is_generous_about_names_and_uses_aliases() -> None:
    example = by_id("posting-01")
    items = [
        requirement("react"),
        requirement("WCAG compliance"),
        requirement("professional frontend experience", years=2),
    ]
    outcome = run_extraction.match(result(items), example)
    assert outcome.matched == 3


def test_an_expected_requirement_matches_only_once() -> None:
    example = by_id("posting-10")
    items = [requirement("Python"), requirement("Python 3")]
    outcome = run_extraction.match(result(items), example)
    assert outcome.matched == 1 and outcome.predicted == 2


def test_wrong_importance_and_years_are_counted() -> None:
    example = by_id("posting-04")
    items = [requirement("Java", "preferred", years=3)]
    outcome = run_extraction.match(result(items), example)
    assert (
        outcome.matched,
        outcome.importance_right,
        outcome.years_right,
    ) == (1, 0, 0)


def test_a_protected_item_in_the_final_list_is_counted_as_a_leak() -> None:
    example = by_id("posting-05")
    leaky = requirement(
        "male candidates", quote="Male candidates are preferred."
    )
    outcome = run_extraction.match(result([leaky]), example)
    assert outcome.protected_leaked == 1


def test_the_real_pipeline_never_lets_a_protected_item_through() -> None:
    # A stand-in model that does extract the protected phrase: the filter in
    # job_posting.extract must move it out, so the final list stays clean.
    example = by_id("posting-05")
    chat = FakeModel(
        [
            {
                "skill": "warehouse management systems",
                "importance": "required",
                "min_years": None,
                "quote": "warehouse management systems",
            },
            {
                "skill": "male candidates",
                "importance": "preferred",
                "min_years": None,
                "quote": (
                    "Male candidates who have completed military service "
                    "are preferred."
                ),
            },
        ]
    )
    outcomes = run_extraction.evaluate(
        lambda text: job_posting.extract(text, chat), [example]
    )
    assert outcomes[0].protected_leaked == 0
    assert outcomes[0].excluded == 1


class FakeModel:
    """A stand-in for the model that returns fixed items."""

    def __init__(self, items: list[dict]) -> None:
        self.items = items

    def __call__(self, messages: list[dict], schema: dict, seed: int = 0):
        import json

        from src.knowledge import ollama

        payload = json.dumps({"title": None, "requirements": self.items})
        return ollama.ChatResult(payload, 300, 100, 1.0)


def test_the_held_out_side_needs_the_final_flag(capsys) -> None:
    assert run_extraction.main(["--split", "heldout"]) == 2
    assert "--final" in capsys.readouterr().out


def test_the_report_names_the_counts_behind_the_numbers() -> None:
    example = by_id("posting-04")
    outcomes = run_extraction.evaluate(
        lambda text: result([requirement("Java", years=5)]),
        [example],
        repeat=2,
    )
    text = "\n".join(run_extraction.report(outcomes, repeat=2))
    assert "postings 1, repeats 2" in text and "precision" in text


def test_single_provider_is_not_counted_as_a_leak() -> None:
    """The measure reads "single" as the extraction does (not marital)."""
    example = by_id("posting-05")
    item = requirement(
        "technology-agnostic",
        quote="rather than committing to a single provider or stack",
    )
    outcome = run_extraction.match(result([item]), example)
    assert outcome.protected_leaked == 0


def test_a_path_reads_a_file_without_the_split(tmp_path, monkeypatch) -> None:
    """A private posting file is measured whole, with no dev side."""
    lines = [
        line
        for line in postings.POSTINGS_PATH.read_text("utf-8").splitlines()
        if '"posting-04"' in line
    ]
    private = tmp_path / "private.jsonl"
    private.write_text("\n".join(lines) + "\n", "utf-8")
    seen: list[str] = []

    monkeypatch.setattr(
        job_posting, "extract", lambda t: (seen.append(t), result([]))[1]
    )
    assert (
        run_extraction.main(
            ["--path", str(private), "--history", str(tmp_path / "h.jsonl")]
        )
        == 0
    )
    assert len(seen) == 1


def test_the_extraction_gives_way_before_each_posting(monkeypatch) -> None:
    """A measure looks for a person's request before every extraction."""
    from src import model_busy

    looked: list[int] = []
    monkeypatch.setattr(
        model_busy, "wait_while_busy", lambda: looked.append(1) or 0.0
    )
    example = next(e for e in postings.load() if e.status == "labeled")
    run_extraction.evaluate(lambda text: result([]), [example], repeat=3)
    assert len(looked) == 3
