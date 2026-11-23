"""The CV files written for the interface tour."""

from pathlib import Path

from eval import tour_files


def test_the_tour_gets_six_pdf_files(tmp_path: Path) -> None:
    assert tour_files.main([str(tmp_path)]) == 0
    files = sorted(tmp_path.glob("*.pdf"))
    assert len(files) == tour_files.COUNT
    assert all(f.read_bytes().startswith(b"%PDF-") for f in files)


def test_a_missing_folder_argument_is_refused() -> None:
    assert tour_files.main([]) == 2
