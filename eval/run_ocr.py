"""Measure the CV reading: OCR accuracy and the time per CV.

Three parts, each one needs `task up` and the GPU:

- accuracy: synthetic pages with a known text (eval/ocr_cases.py) in four
  conditions and two languages; token F1 and line recall per condition;
- real: a seeded random sample of the real resume PDFs under data/raw,
  for time per page and for empty answers. Real CVs have no known text,
  so no accuracy is measured on them. Their text never leaves this
  process: only counts and times are printed or kept;
- swap: reading and structuring a few real CVs one by one against a batch
  with the OCR model loaded once, to see what the model swap costs.

The real CVs are personal data until proven otherwise (CLAUDE.md): they
go to the local model only, and nothing from their text is printed.

Run `uv run python -m eval.run_ocr --part accuracy`.
"""

import argparse
import random
import statistics
import sys
import time
from collections import defaultdict
from pathlib import Path

from eval import metrics, ocr_cases, ocr_text
from src.knowledge import cv_structure, ocr

PDF_ROOT = Path(__file__).parent.parent / "data" / "raw" / "resume_pdfs"
SAMPLE_SEED = 0


def spread(values: list[float]) -> str:
    """Write mean, n and the spread of a list of numbers."""
    s = metrics.summarize(values)
    label = "95% CI" if s.kind == "ci" else "range"
    return f"{s.mean:.3f} (n={s.n}, {label} {s.low:.3f}-{s.high:.3f})"


def accuracy(per_cell: int, repeat: int) -> None:
    """Read synthetic pages and print the scores per condition."""
    scores: dict[tuple[str, str], list[tuple[float, float, float]]] = (
        defaultdict(list)
    )
    same = total = 0
    for seed in range(per_cell):
        for language in ("en", "tr"):
            for condition in ocr_cases.CONDITIONS:
                page = ocr_cases.render(seed, language, condition)
                source = "\n".join(page.lines)
                texts = []
                for _ in range(repeat):
                    started = time.perf_counter()
                    text = ocr.read_cv(page.png).text
                    seconds = time.perf_counter() - started
                    texts.append(text)
                scores[(condition, language)].append(
                    (
                        ocr_text.token_f1(texts[0], source),
                        ocr_text.line_recall(texts[0], list(page.lines)),
                        seconds,
                    )
                )
                if repeat > 1:
                    total += 1
                    same += len(set(texts)) == 1
    print(f"accuracy: {per_cell} pages per cell, {repeat} repeat(s)")
    print("condition language  token F1 | line recall | s per page")
    for (condition, language), rows in sorted(scores.items()):
        f1s, recalls, times = (
            list(column) for column in zip(*rows, strict=True)
        )
        print(
            f"{condition:9} {language:8} {spread(f1s)} | "
            f"{spread(recalls)} | {statistics.mean(times):.1f}"
        )
    if repeat > 1:
        print(f"identical text on every repeat: {same} of {total} pages")


def real_files(count: int) -> list[Path]:
    """Pick a seeded random sample of the real resume PDFs."""
    files = sorted(PDF_ROOT.rglob("*.pdf"))
    if not files:
        raise SystemExit(f"no PDFs under {PDF_ROOT}: run `task download-data`")
    return random.Random(SAMPLE_SEED).sample(files, count)


def real(count: int) -> None:
    """Read a sample of real CVs and print time and empty-answer counts."""
    seconds: list[float] = []
    words: list[int] = []
    errors: dict[str, int] = defaultdict(int)
    from_layer = 0
    for path in real_files(count):
        try:
            result = ocr.read_cv(path.read_bytes())
        except (ocr.CvFileError, ocr.OcrError) as error:
            errors[type(error).__name__ + ": " + str(error)] += 1
            continue
        seconds.append(result.seconds)
        words.append(len(result.text.split()))
        from_layer += result.ocr_pages == 0
    print(f"real CVs: {count} sampled (seed {SAMPLE_SEED}), 1 repeat")
    print(f"  read: {len(seconds)}, failed: {sum(errors.values())}")
    for reason, number in errors.items():
        print(f"  failure x{number}: {reason}")
    if seconds:
        ordered = sorted(seconds)
        print(
            f"  seconds per CV: mean {statistics.mean(seconds):.1f}, "
            f"median {statistics.median(seconds):.1f}, "
            f"min {ordered[0]:.1f}, max {ordered[-1]:.1f}"
        )
        print(
            f"  words per CV: median {statistics.median(words):.0f}, "
            f"min {min(words)}, max {max(words)}"
        )
        print(f"  CVs read from a text layer without the model: {from_layer}")


def one_by_one(blobs: list[bytes]) -> float:
    """Read and structure each CV in turn; return the total seconds."""
    started = time.perf_counter()
    for data in blobs:
        cv_structure.structure(ocr.read_cv(data).text)
    return time.perf_counter() - started


def in_batch(blobs: list[bytes]) -> float:
    """Read all CVs with one model load, then structure them."""
    started = time.perf_counter()
    for outcome in ocr.read_many(blobs):
        if outcome.result:
            cv_structure.structure(outcome.result.text)
    return time.perf_counter() - started


def swap(count: int, repeat: int) -> None:
    """Compare one by one against a batch on a few real CVs."""
    blobs = [path.read_bytes() for path in real_files(count)]
    results: dict[str, list[float]] = {"one by one": [], "batch": []}
    for _ in range(repeat):
        for name, run in (("one by one", one_by_one), ("batch", in_batch)):
            cv_structure.structure("Skills\nSQL")  # start with qwen loaded
            results[name].append(run(blobs))
    print(f"swap: {count} real CVs per run, {repeat} repeat(s)")
    for name, totals in results.items():
        per_cv = [t / count for t in totals]
        print(
            f"  {name:10} seconds per CV: mean {statistics.mean(per_cv):.1f}, "
            f"range {min(per_cv):.1f}-{max(per_cv):.1f} (n={len(per_cv)} runs)"
        )


def main(argv: list[str] | None = None) -> int:
    """Run one part of the measurement; return an exit code."""
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument(
        "--part", choices=["accuracy", "real", "swap"], required=True
    )
    parser.add_argument("--per-cell", type=int, default=10)
    parser.add_argument("--count", type=int, default=30)
    parser.add_argument("--repeat", type=int, default=1)
    args = parser.parse_args(argv)
    if args.part == "accuracy":
        accuracy(args.per_cell, args.repeat)
    elif args.part == "real":
        real(args.count)
    else:
        swap(args.count, args.repeat)
    return 0


if __name__ == "__main__":
    sys.exit(main())
