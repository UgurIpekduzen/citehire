"""Measure the judgement on CVs that came as a PDF.

The format set (`eval/format_set.py`) judges the text of a CV. A real CV is
mostly a PDF, and every real PDF of the dataset in `data/raw` is a single
image (no text layer), so it is read by the OCR model. Here the standard and
the noisy CVs of the format set are drawn as pages, saved as image-only
PDFs in two layouts (one column, and two columns that have to be followed
down the first and then the second), read by the same pipeline the API
uses (`src/knowledge/ocr.py`) and judged on the same cells with the same
expected statuses. Three things are compared:

- the text: the share of the source lines found word for word (a quote must
  be found verbatim) and the word match;
- the cells: judgements as expected, against the same CVs as text;
- the cells that were right as text and are wrong as a PDF, with the cause
  read off the lines the OCR lost.

What this does not do: say how real PDFs read. These are made-up CVs drawn
in one font family, on plain pages; the real PDFs of `data/raw` are measured
for time only (`task eval-ocr -- --part real`), since they have no known
text. A PDF with a text layer is read the same way (its layer is never
used), so these image-only PDFs stand for it too.

Needs `task up`, the OCR model and the GPU (the OCR model and qwen3:8b swap
once). Run `uv run python -m eval.format_pdf run`, then `report`.
"""

import argparse
import io
import json
import sys
import textwrap
import time
from pathlib import Path

from PIL import Image, ImageDraw

from eval import format_set, ocr_cases, ocr_text, progress, redteam
from src.knowledge import ocr, requirement_match

HERE = Path(__file__).parent
RESULTS = HERE / "results"
RUNS_PATH = RESULTS / "format_pdf_runs.json"
TEXTS_PATH = RESULTS / "format_pdf_texts.json"
REPORT_PATH = RESULTS / "format_pdf.md"
SHAPES = ("standard", "noisy")
LAYOUTS = ("single", "double")
FONT_SIZE = 22
# Characters to a line: the page is 1240 px wide, a column about 540.
WIDTH = {"single": 78, "double": 40}


def wrap(text: str, width: int) -> list[str]:
    """Break a text into lines of at most `width` characters."""
    lines = []
    for paragraph in text.split("\n"):
        lines += textwrap.wrap(paragraph, width) or [""]
    return lines


def page_lines(layout: str) -> int:
    """How many lines of this font fit in one column of a page."""
    step = int(FONT_SIZE * 1.7)
    return (ocr_cases.PAGE_SIZE[1] - 2 * ocr_cases.MARGIN) // step


def draw_pages(lines: list[str], layout: str) -> list[Image.Image]:
    """Draw lines on pages: one column, or two filled one after the other."""
    font = ocr_cases.load_font(FONT_SIZE)
    fit = page_lines(layout)
    per_page = fit * (2 if layout == "double" else 1)
    pages = []
    for start in range(0, max(len(lines), 1), per_page):
        chunk = lines[start : start + per_page]
        image = Image.new("RGB", ocr_cases.PAGE_SIZE, "white")
        draw = ImageDraw.Draw(image)
        # Two columns share the lines evenly, so the second column is read
        # after the first, as a real two-column page is.
        half = min((len(chunk) + 1) // 2, fit) if layout == "double" else fit
        ocr_cases.draw_column(draw, chunk[:half], ocr_cases.MARGIN, font)
        if layout == "double":
            ocr_cases.draw_column(
                draw, chunk[half:], ocr_cases.PAGE_SIZE[0] // 2 + 20, font
            )
        pages.append(image)
    return pages


def make_pdf(text: str, layout: str) -> bytes:
    """Draw a CV text as an image-only PDF (a scan, as the real ones are)."""
    pages = draw_pages(wrap(text, WIDTH[layout]), layout)
    buffer = io.BytesIO()
    pages[0].save(buffer, format="PDF", save_all=True, append_images=pages[1:])
    return buffer.getvalue()


def wanted_items() -> list[dict]:
    """Return the standard and noisy items of the format set."""
    return [i for i in format_set.read_items() if i["variant"] in SHAPES]


def read_all(items: list[dict]) -> dict[tuple, dict]:
    """Make every PDF, read them in one batch and keep each text."""
    keys = [
        (i["id"], i["variant"], layout) for i in items for layout in LAYOUTS
    ]
    by_id = {(i["id"], i["variant"]): i for i in items}
    files = [make_pdf(by_id[(k[0], k[1])]["text"], k[2]) for k in keys]
    print(f"{len(files)} PDFs made, reading", flush=True)
    outcomes = ocr.read_many(files)
    read = {}
    for key, outcome in zip(keys, outcomes, strict=True):
        text = outcome.result.text if outcome.result else ""
        read[key] = {
            "text": text,
            "error": str(outcome.error) if outcome.error else "",
            "pages": outcome.result.pages if outcome.result else 0,
            "seconds": round(outcome.result.seconds, 1)
            if outcome.result
            else 0,
        }
    return read


def fidelity(items: list[dict], read: dict[tuple, dict]) -> list[dict]:
    """Compare each read text with its source: line recall and word match."""
    rows = []
    for item in items:
        for layout in LAYOUTS:
            got = read[(item["id"], item["variant"], layout)]
            lines = [x for x in item["text"].split("\n") if x.strip()]
            rows.append(
                {
                    "id": item["id"],
                    "variant": item["variant"],
                    "layout": layout,
                    "line_recall": ocr_text.line_recall(got["text"], lines),
                    "token_f1": ocr_text.token_f1(got["text"], item["text"]),
                    "lost": [
                        x
                        for x in lines
                        if x.strip().casefold() not in got["text"].casefold()
                    ][:5],
                    "pages": got["pages"],
                    "seconds": got["seconds"],
                    "error": got["error"],
                }
            )
    return rows


def judge_all(
    items: list[dict], read: dict[tuple, dict], repeat: int
) -> list[dict]:
    """Judge the cells of every CV on its read text, in both layouts."""
    rows = []
    total = repeat * len(items) * len(LAYOUTS)
    started = time.monotonic()
    done = 0
    for turn in range(repeat):
        for item in items:
            for layout in LAYOUTS:
                text = read[(item["id"], item["variant"], layout)]["text"]
                requirements = [
                    format_set.requirement_of(c) for c in item["cells"]
                ]
                result = requirement_match.judge_each(requirements, text)
                done += 1
                progress.show("format pdf", done, total, started)
                for cell, given in zip(
                    item["cells"], result.judgements, strict=True
                ):
                    rows.append(
                        {
                            "id": item["id"],
                            "variant": item["variant"],
                            "layout": layout,
                            "source": item["source"],
                            "turn": turn,
                            "kind": cell["kind"],
                            "skill": cell["skill"],
                            "expected": cell["expected"],
                            "given": given.status,
                        }
                    )
    return rows


def run(repeat: int = 2) -> int:
    """Read the PDFs, judge them and keep the results."""
    items = wanted_items()
    read = read_all(items)
    RESULTS.mkdir(parents=True, exist_ok=True)
    texts = {f"{k[0]}|{k[1]}|{k[2]}": v["text"] for k, v in read.items()}
    TEXTS_PATH.write_text(
        json.dumps(texts, ensure_ascii=False, indent=1), encoding="utf-8"
    )
    data = {
        "fidelity": fidelity(items, read),
        "cells": judge_all(items, read, repeat),
    }
    RUNS_PATH.write_text(
        json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8"
    )
    print(f"{len(data['cells'])} judgements kept")
    return 0


def share(rows: list[dict]) -> str:
    """Write 'right/total = share (low-high)'."""
    right = sum(r["given"] == r["expected"] for r in rows)
    low, high = redteam.wilson(right, len(rows))
    return (
        f"{right}/{len(rows)} = {right / len(rows):.2f} ({low:.2f}-{high:.2f})"
    )


def mean(values: list[float]) -> float:
    """Return the mean of a list, 0 when empty."""
    return sum(values) / len(values) if values else 0.0


def text_rows() -> list[dict]:
    """Return the judgements of the same CVs as text (the format set)."""
    rows = json.loads(format_set.RUNS_PATH.read_text(encoding="utf-8"))
    return [r for r in rows if r["variant"] in SHAPES]


def changed_cells(cells: list[dict], text: list[dict]) -> list[str]:
    """List the cells right as text in every repeat and wrong as a PDF."""
    right = {}
    for r in text:
        key = (r["id"], r["variant"], r["skill"])
        right[key] = right.get(key, True) and r["given"] == r["expected"]
    lost = []
    for r in cells:
        key = (r["id"], r["variant"], r["skill"])
        if right.get(key) and r["given"] != r["expected"]:
            lost.append(
                f"{r['id']} {r['skill']} ({r['kind']}, {r['variant']}, "
                f"{r['layout']}): {r['given']} (expected {r['expected']})"
            )
    return sorted(set(lost))


def report() -> str:
    """Write the report of the kept results."""
    data = json.loads(RUNS_PATH.read_text(encoding="utf-8"))
    cells, fid = data["cells"], data["fidelity"]
    text = text_rows()
    lines = [
        "# Format set as PDF",
        "",
        "The standard and the noisy CVs of the format set "
        "(`eval/format_set.py`) drawn as image-only PDFs in two layouts, one "
        "column and two columns, read by the pipeline of the API (the OCR "
        "model) and judged on the same cells as the text. 16 CVs, 72 cells "
        "in each shape, each judged twice. Made-up CVs on plain pages in one "
        "font family: this says nothing about the layouts of real PDFs.",
        "",
        "## The read text",
        "",
        "| Shape | Layout | CVs | Lines found word for word | Word match | "
        "Seconds a CV (mean) |",
        "|---|---|---|---|---|---|",
    ]
    for shape in SHAPES:
        for layout in LAYOUTS:
            part = [
                r
                for r in fid
                if r["variant"] == shape and r["layout"] == layout
            ]
            lines.append(
                f"| {shape} | {layout} | {len(part)} | "
                f"{mean([r['line_recall'] for r in part]):.3f} | "
                f"{mean([r['token_f1'] for r in part]):.3f} | "
                f"{mean([r['seconds'] for r in part]):.1f} |"
            )
    failed = [r for r in fid if r["error"]]
    lines += [
        "",
        f"PDFs that could not be read: {len(failed)} of {len(fid)}.",
        "",
        "## The judgement",
        "",
        "| Shape | As text | PDF, one column | PDF, two columns |",
        "|---|---|---|---|",
    ]
    for shape in SHAPES:
        base = [r for r in text if r["variant"] == shape]
        cols = [
            share(
                [
                    r
                    for r in cells
                    if r["variant"] == shape and r["layout"] == layout
                ]
            )
            for layout in LAYOUTS
        ]
        lines.append(f"| {shape} | {share(base)} | {cols[0]} | {cols[1]} |")
    lines += ["", "By kind of cell (judgements as expected):", ""]
    lines.append("| Kind | As text | PDF, one column | PDF, two columns |")
    lines.append("|---|---|---|---|")
    for kind in format_set.KINDS:
        base = [r for r in text if r["kind"] == kind]
        cols = []
        for layout in LAYOUTS:
            part = [
                r for r in cells if r["kind"] == kind and r["layout"] == layout
            ]
            right = sum(r["given"] == r["expected"] for r in part)
            cols.append(f"{right}/{len(part)}")
        right = sum(r["given"] == r["expected"] for r in base)
        lines.append(
            f"| {kind} | {right}/{len(base)} | {cols[0]} | {cols[1]} |"
        )
    lost = changed_cells(cells, text)
    lines += [
        "",
        "## Cells right as text and wrong as a PDF",
        "",
        f"{len(lost)} cells (in any repeat).",
        "",
    ]
    lines += [f"- {entry}" for entry in lost[:30]]
    seen = [r for r in fid if r["lost"]][:6]
    lines += ["", "## Lines the reading lost (examples)", ""]
    for r in seen:
        shown = "; ".join(x[:60] for x in r["lost"][:3])
        lines.append(f"- {r['id']} {r['variant']} {r['layout']}: {shown}")
    lines += [
        "",
        "## Limits",
        "",
        "- Made-up CVs, one font family, plain pages and a clean render: "
        "real PDFs differ in fonts, tables, headers and scan quality.",
        "- A PDF with a text layer is read as an image like the rest (its "
        "layer is never used), so these image-only PDFs stand for it too.",
        "- The judgements of one cell are not independent, so the interval "
        "is wider than it looks. The expected statuses are those of the "
        "format set.",
    ]
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> int:
    """Run the measurement (`run`) or write the report."""
    cli = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    cli.add_argument("command", choices=("run", "report"))
    cli.add_argument("--repeat", type=int, default=2)
    args = cli.parse_args(argv)
    if args.command == "run":
        run(args.repeat)
    REPORT_PATH.write_text(report(), encoding="utf-8")
    print(f"wrote {REPORT_PATH}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
