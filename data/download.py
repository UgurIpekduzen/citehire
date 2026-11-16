"""Download the two public Kaggle resume datasets into data/raw/.

Both datasets are public, so no Kaggle account or API key is needed.
Licence: MIT, as declared on each dataset page (read on 2026-11-09). The
declaration is the uploader's own and says nothing about where the resumes
came from. Decided 2026-11-17: Kaggle does not host real personal data, so
the sets are taken as synthetic; the files still stay local (data/ is
git-ignored), the identity columns of the structured set are never used
and are replaced by Faker values before any text leaves the machine.

This module only fetches and checks files. It never prints or logs row
content.
"""

from dataclasses import dataclass
from pathlib import Path

import kagglehub

RAW_DIR = Path(__file__).parent / "raw"


@dataclass(frozen=True)
class Dataset:
    """A Kaggle dataset pinned to one version, and what it must contain.

    Attributes:
        handle: Kaggle handle including the version, so every machine
            loads the same files.
        folder: Subfolder of the raw directory the files are placed in.
        files: Names of the files that must exist directly in the folder.
        pdf_count: Number of PDF files that must exist anywhere below the
            folder, or None when the dataset holds no PDFs.
    """

    handle: str
    folder: str
    files: tuple[str, ...] = ()
    pdf_count: int | None = None


# Pinned to the versions that were inspected. A new upstream version may
# change file names or counts, which the check below would then report.
DATASETS = (
    Dataset(
        handle="hadikp/resume-data-pdf/versions/1",
        folder="resume_pdfs",
        pdf_count=8905,
    ),
    Dataset(
        handle="suriyaganesh/resume-dataset-structured/versions/2",
        folder="resume_tables",
        files=(
            "01_people.csv",
            "02_abilities.csv",
            "03_education.csv",
            "04_experience.csv",
            "05_person_skills.csv",
            "06_skills.csv",
        ),
    ),
)


def problems(target: Path, dataset: Dataset) -> list[str]:
    """Check a downloaded dataset folder against what it must contain.

    Args:
        target: The folder the dataset was downloaded into.
        dataset: The pinned dataset description.

    Returns:
        A list of problems; empty when the folder is complete.
    """
    found: list[str] = []
    for name in dataset.files:
        if not (target / name).is_file():
            found.append(f"missing file: {name}")
    if dataset.pdf_count is not None:
        count = sum(1 for _ in target.rglob("*.pdf"))
        if count != dataset.pdf_count:
            found.append(
                f"expected {dataset.pdf_count} PDF files, found {count}"
            )
    return found


def fetch(dataset: Dataset, raw_dir: Path = RAW_DIR) -> Path:
    """Download one dataset into its folder unless it is already complete.

    Args:
        dataset: The dataset to download.
        raw_dir: The folder that holds all raw datasets.

    Returns:
        The folder the dataset is in.

    Raises:
        RuntimeError: If the folder is incomplete after the download.
    """
    target = raw_dir / dataset.folder
    if target.is_dir() and not problems(target, dataset):
        return target
    kagglehub.dataset_download(dataset.handle, output_dir=str(target))
    left = problems(target, dataset)
    if left:
        raise RuntimeError(f"{dataset.handle}: " + "; ".join(left))
    return target


def download(raw_dir: Path = RAW_DIR) -> list[Path]:
    """Download every dataset and return the folders they are in."""
    return [fetch(dataset, raw_dir) for dataset in DATASETS]


if __name__ == "__main__":
    for folder in download():
        print(f"ready: {folder}")
