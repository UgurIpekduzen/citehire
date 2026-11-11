"""Measure reading a CV and the swap between the OCR model and qwen3:8b.

Written in CITE-170. It draws a synthetic CV page, makes a PDF from it
and runs, in turns: read the page (OCR), structure the text (qwen3:8b).
The OCR model and the language model do not fit into memory together, so
Ollama swaps them; the second and later turns show what a swap costs.

The CV is made up here, nothing real is read. Needs `task up` and a GPU.
Run: `uv run python -m eval.experiments.ocr_swap_check --turns 4`.
"""

import argparse
import io
import statistics
import subprocess
import time

from PIL import Image, ImageDraw, ImageFont

from src.knowledge import cv_structure, ocr

CV_TEXT = """Candidate C-2001
Backend developer

Work Experience
Backend Developer, Northwind Ltd, 2021-2025
Built REST APIs in Go and PostgreSQL.
Led the move to Kubernetes.

Education
BSc Software Engineering, Example Technical University, 2014-2018

Skills
Go, Python, PostgreSQL, Docker, Kubernetes
"""
FONT_SIZE = 26
LINE_HEIGHT = 44


def scanned_pdf() -> bytes:
    """Draw the CV as an image-only PDF, as a scan would be."""
    font = ImageFont.load_default(size=FONT_SIZE)
    image = Image.new("RGB", (1240, 1754), "white")
    draw = ImageDraw.Draw(image)
    for number, line in enumerate(CV_TEXT.splitlines()):
        draw.text(
            (80, 80 + LINE_HEIGHT * number), line, fill="black", font=font
        )
    buffer = io.BytesIO()
    image.save(buffer, format="PDF")
    return buffer.getvalue()


def memory() -> str:
    """Report the used and available RAM in MB."""
    fields = (
        subprocess.run(
            ["free", "-m"], capture_output=True, text=True, check=True
        )
        .stdout.splitlines()[1]
        .split()
    )
    return f"used {fields[2]} MB, available {fields[6]} MB"


def main() -> None:
    """Run the turns and print one line per turn and a summary."""
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--turns", type=int, default=4)
    args = parser.parse_args()
    data = scanned_pdf()
    reads: list[float] = []
    structures: list[float] = []
    print("turn  ocr_s  structure_s  fields  memory after the turn")
    for turn in range(args.turns):
        started = time.perf_counter()
        text = ocr.read_cv(data).text
        reads.append(time.perf_counter() - started)
        started = time.perf_counter()
        cv = cv_structure.structure(text)
        structures.append(time.perf_counter() - started)
        print(
            f"{turn:4} {reads[-1]:6.1f} {structures[-1]:12.1f}  "
            f"{len(cv.experience)}/{len(cv.education)}/{len(cv.skills)}  "
            f"{memory()}",
            flush=True,
        )
    print(
        f"ocr: mean {statistics.mean(reads):.1f} s, "
        f"range {min(reads):.1f}-{max(reads):.1f}; structure: mean "
        f"{statistics.mean(structures):.1f} s, "
        f"range {min(structures):.1f}-{max(structures):.1f} "
        f"(n={args.turns} turns, 1 page)"
    )


if __name__ == "__main__":
    main()
