"""Write CV files (image-only PDFs) for the interface tour.

The tour (`task web:tour`) drives a real browser, and the interface takes
files only: a CV text is read from the page by the OCR model like any other
CV. This writes the first six made-up candidates of the demo set
(`eval/demo_set.py`) as PDFs, one column, into the folder given (the tour
mounts it). It reads no model and sends nothing anywhere.

Run `uv run python -m eval.tour_files data/tour/cvs`.
"""

import sys
from pathlib import Path

from eval import demo, demo_set, format_pdf

COUNT = 6


def main(argv: list[str] | None = None) -> int:
    """Write the files; the folder is the one argument."""
    args = sys.argv[1:] if argv is None else argv
    if len(args) != 1:
        print("usage: python -m eval.tour_files FOLDER")
        return 2
    folder = Path(args[0])
    folder.mkdir(parents=True, exist_ok=True)
    for old in folder.glob("*.pdf"):
        old.unlink()
    for number, candidate in enumerate(demo_set.CANDIDATES[:COUNT], 1):
        pdf = format_pdf.make_pdf(demo.cv_text(candidate), "single")
        (folder / f"cv-{number}.pdf").write_bytes(pdf)
    print(f"wrote {COUNT} files to {folder}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
