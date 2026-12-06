from src.api import repository
from src.knowledge import job_posting


def extraction(general=()):
    return job_posting.Extraction("t", (), (), (), 1, 1, 0.1, tuple(general))


def test_general_years_survive_the_store() -> None:
    kept = extraction([job_posting.GeneralYears(3, "3 years of experience")])
    back = repository.extraction_from_json(repository.extraction_to_json(kept))
    assert back.general_years == kept.general_years


def test_a_row_saved_before_the_field_has_none() -> None:
    text = repository.extraction_to_json(extraction())
    old = text.replace('"general_years": [], ', "")
    assert "general_years" not in old
    assert repository.extraction_from_json(old).general_years == ()
