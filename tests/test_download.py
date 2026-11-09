from pathlib import Path

from data.download import DATASETS, Dataset, problems


def test_complete_folder_has_no_problems(tmp_path: Path) -> None:
    dataset = Dataset(handle="x/y/versions/1", folder="t", files=("a.csv",))
    (tmp_path / "a.csv").write_text("id\n")
    assert problems(tmp_path, dataset) == []


def test_missing_file_is_reported(tmp_path: Path) -> None:
    dataset = Dataset(handle="x/y/versions/1", folder="t", files=("a.csv",))
    assert problems(tmp_path, dataset) == ["missing file: a.csv"]


def test_pdf_count_is_checked_below_subfolders(tmp_path: Path) -> None:
    dataset = Dataset(handle="x/y/versions/1", folder="t", pdf_count=2)
    (tmp_path / "Category").mkdir()
    (tmp_path / "Category" / "one.pdf").write_bytes(b"")
    assert problems(tmp_path, dataset) == ["expected 2 PDF files, found 1"]
    (tmp_path / "two.pdf").write_bytes(b"")
    assert problems(tmp_path, dataset) == []


def test_handles_are_pinned_to_a_version() -> None:
    assert all("/versions/" in dataset.handle for dataset in DATASETS)
