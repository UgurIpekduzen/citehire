"""Write CV files (image-only PDFs) for the interface tour.

The tour (`task web:tour`) drives a real browser, and the interface takes
files only: a CV text is read from the page by the OCR model like any other
CV. This writes six made-up candidates of the demo set
(`eval/demo_set.py`) as PDFs, one column, into the folder given (the tour
mounts it), and one more in `applicant/` with that candidate's made-up name
and e-mail address, for the step that applies through the job site
simulation. It reads no model and sends nothing anywhere.

Run `uv run python -m eval.tour_files data/tour/cvs`.
"""

import json
import sys
from pathlib import Path

from eval import demo, demo_set, format_pdf

# The candidates the team adds, by their place in the demo set. Chosen so
# that no CV of the tour is a near copy of another: the demo set has such
# pairs on purpose, and the shortlist marks them "same CV".
TEAM = (2, 3, 4, 5, 11, 12)
COUNT = len(TEAM)
# The candidate who applies on the job site instead of being added by the
# team.
APPLICANT = 0


def write_pdf(path: Path, candidate: demo_set.Candidate) -> None:
    """Write one candidate's CV as a one column PDF."""
    path.write_bytes(format_pdf.make_pdf(demo.cv_text(candidate), "single"))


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
    for number, place in enumerate(TEAM, 1):
        write_pdf(folder / f"cv-{number}.pdf", demo_set.CANDIDATES[place])
    own = folder / "applicant"
    own.mkdir(exist_ok=True)
    applicant = demo_set.CANDIDATES[APPLICANT]
    write_pdf(own / "cv.pdf", applicant)
    who = demo.identity(applicant.key)
    (own / "who.json").write_text(
        json.dumps({"name": who["name"], "email": who["email"]}),
        encoding="utf-8",
    )
    print(f"wrote {COUNT} files and an applicant to {folder}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
