"""The CV files written for the interface tour."""

import json
from pathlib import Path

from eval import demo, demo_set, tour_files
from src.knowledge import padding


def test_no_cv_of_the_tour_copies_another() -> None:
    """The shortlist of the recording shows no "same CV" mark.

    The first three lines are the made-up identity, which the application
    cuts before it compares.
    """
    places = (tour_files.APPLICANT, *tour_files.TEAM)
    bodies = [
        demo.cv_text(demo_set.CANDIDATES[i]).split("\n", 3)[3] for i in places
    ]
    assert padding.duplicates(bodies) == {}


def test_the_tour_gets_six_pdf_files(tmp_path: Path) -> None:
    assert tour_files.main([str(tmp_path)]) == 0
    files = sorted(tmp_path.glob("*.pdf"))
    assert len(files) == tour_files.COUNT
    assert all(f.read_bytes().startswith(b"%PDF-") for f in files)


def test_the_applicant_matches_the_cv_file(tmp_path: Path) -> None:
    """The form's name and e-mail are written beside the applicant's file."""
    assert tour_files.main([str(tmp_path)]) == 0
    own = tmp_path / "applicant"
    assert (own / "cv.pdf").read_bytes().startswith(b"%PDF-")
    who = json.loads((own / "who.json").read_text(encoding="utf-8"))
    assert who["email"].endswith("@example.org") and who["name"]


def test_a_missing_folder_argument_is_refused() -> None:
    assert tour_files.main([]) == 2
