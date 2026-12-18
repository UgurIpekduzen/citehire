"""Does the retrieval embedding on the CPU keep the judgement and save time?

A CV past the window is read in parts: its lines are embedded by `bge-m3`
through the model server, which holds one model, so each CV makes the server
swap the language model out and back (`eval/results/retrieval_quality.md`:
14.5 s against 6.4 s a CV). `multilingual-e5-small` runs by ONNX in this
process on the processor, so the server keeps the language model loaded.
This runs the same long CVs of `eval/retrieval_quality.py` with each
embedding model, one after the other in the same session.

Decision rule, written before the first run (2026-12-18): e5 replaces
bge-m3 when BOTH hold.
1. Accuracy: on the format cells in parts (the first two repeats, 240
   cells) e5 has at most 2 cells fewer right than bge-m3 run now.
2. Time: the mean seconds of a CV in parts with e5 are at least 30% below
   those with bge-m3 (all repeats, the same CVs).
Read besides, with no threshold of their own: the third repeat, the
accuracy by kind of requirement, nDCG@5 of the three long shapes, the CV
past the window (every expected status, the time), the models seen loaded
by `/api/ps` every 2 s and the `/api/embed` requests the server logged
(none expected with e5). If either rule fails, bge-m3 stays and the result
is written. The bge-m3 arm is run again here, not taken from the run of
2026-12-17, because the judgement changed since (version 19).

Second question, added 2026-12-18 after `eval/hybrid_retrieval.py` found
the evidence in the chunks of 600 characters as often as in 1200 (96 of 96
cells with e5): the arm `e5_600` is e5 with a budget of 600 characters.
Rule written before its run: the budget comes down to 600 when `e5_600`
has at least 345 of 360 format cells right (0.958, what bge-m3 reached at
1200 and the bar of the task) and its mean seconds of a CV are not above
those of `e5` at 1200. Otherwise the budget stays 1200.

Note of 2026-12-18, after the application moved to e5: the results below
were made while the application still embedded with bge-m3 and the e5 arms
patched `parts_for` with the same code and the same prefixes. The e5 vectors
of `src/knowledge/e5.py` were then compared with those of `eval.ablation_
embedding.OnnxEmbedder` on sample texts and differ by 0.0. A new run uses
the application's path for the e5 arms and patches only the bge-m3 arm.

What this does not do: change the application (the application embeds with
`config.EMBED_MODEL`); measure Turkish or real CVs; the CVs are made-up and
English. The patched `parts_for` is the application's own with the e5
prefixes ("passage: " for lines, "query: " for requirements) added.

Run `uv run python -m eval.embed_swap run` (needs `task up` and the GPU,
about an hour), then `report`.
"""

import argparse
import json
import statistics
import subprocess
import sys
from contextlib import contextmanager
from pathlib import Path

import config
from eval import (
    ablation_embedding,
    concurrency,
    metrics,
    retrieval_quality,
)
from src.knowledge import retrieval

RESULTS = Path(__file__).parent / "results"
RUNS_PATH = RESULTS / "embed_swap.json"
REPORT_PATH = RESULTS / "embed_swap.md"
ARMS = ("bge-m3", "e5", "e5_600")
SHORT_BUDGET = 600
# unit name -> (set, way of reading, budget, repeats): the same sets as
# `retrieval_quality`, in parts only, with one more repeat on the format set.
UNITS = {
    "format": ("format", True, config.RETRIEVAL_BUDGET_CHARS, 3),
    "rank": ("rank", True, config.RETRIEVAL_BUDGET_CHARS, 2),
    "very_long": ("very_long", True, config.RETRIEVAL_BUDGET_CHARS, 3),
}
RULE_CELLS = 240
RULE_MISSED = 2
RULE_SHARE = 0.30
CONTAINER = "citehire-ollama-1"


class Bge:
    """The earlier embedding: bge-m3 through the model server."""

    def __init__(self) -> None:
        """Make the client of the model server."""
        self.model = ablation_embedding.OllamaEmbedder()

    def parts_for(
        self,
        queries: list[str],
        cv: str,
        embedder: retrieval.Embed = retrieval.embed,
        budget: int | None = None,
    ) -> list[str]:
        """Give the parts of a CV for each query, without any prefix."""
        found = retrieval.pieces(cv)
        if not found or not queries:
            return [cv for _ in queries]
        lines = self.model.embed([p.text() for p in found], "passage")
        asked = self.model.embed(list(queries), "query")
        size = config.RETRIEVAL_BUDGET_CHARS if budget is None else budget
        return [
            retrieval.shown(retrieval.chosen(found, lines, q, size))
            for q in asked
        ]


@contextmanager
def arm(name: str, bge: Bge | None):
    """Use the embedding model of an arm for the judgements inside.

    The e5 arms use the application's own path (`src/knowledge/e5.py`); only
    the bge-m3 arm patches `parts_for`, as the application no longer asks
    the model server to embed.
    """
    saved = retrieval.parts_for
    if name == "bge-m3" and bge is not None:
        retrieval.parts_for = bge.parts_for
    try:
        yield
    finally:
        retrieval.parts_for = saved


def embed_requests(since: str) -> int:
    """Count the `/api/embed` requests the server logged since a time."""
    log = subprocess.run(
        ["docker", "logs", "--since", since, CONTAINER],
        capture_output=True,
        text=True,
        check=False,
    )
    text = log.stdout + log.stderr
    return sum(1 for line in text.splitlines() if "/api/embed" in line)


def load_runs() -> dict:
    """Read the units kept so far."""
    if RUNS_PATH.exists():
        return json.loads(RUNS_PATH.read_text(encoding="utf-8"))
    return {}


def run_one(unit: str, name: str, bge: Bge | None) -> dict:
    """Run one unit with one arm and keep what the server showed."""
    which, parts, budget, repeat = UNITS[unit]
    if name == "e5_600":
        budget = SHORT_BUDGET
    retrieval_quality.UNITS[f"swap/{unit}"] = (which, parts, budget, repeat)
    stamp = subprocess.run(
        ["date", "-u", "+%Y-%m-%dT%H:%M:%SZ"],
        capture_output=True,
        text=True,
        check=True,
    ).stdout.strip()
    sampler = concurrency.Sampler()
    sampler.start()
    try:
        with arm(name, bge):
            result = retrieval_quality.run_unit(f"swap/{unit}")
    finally:
        sampler.stop_flag.set()
        sampler.join()
    result["models_seen"] = sorted(sampler.models)
    result["embed_requests"] = embed_requests(stamp)
    return result


def run(again: bool, only: str | None) -> int:
    """Run every unit with both arms, alternating, keeping each when done.

    `only` runs one arm again (the other's kept results are not touched).
    """
    runs = load_runs()
    bge = Bge()
    for unit in UNITS:
        for name in ARMS:
            if only and name != only:
                continue
            key = f"{unit}/{name}"
            if key in runs and not again:
                print(f"{key}: kept, skipped")
                continue
            print(f"\n{key}", flush=True)
            runs[key] = run_one(unit, name, bge)
            RUNS_PATH.write_text(
                json.dumps(runs, ensure_ascii=False, indent=1),
                encoding="utf-8",
            )
    print("\ndone")
    return 0


def seconds_of(unit: dict) -> float:
    """Mean seconds of a CV."""
    return statistics.mean(c["seconds"] for c in unit["cvs"])


def hits(rows: list[dict]) -> int:
    """Count the cells with the expected status."""
    return sum(r["given"] == r["expected"] for r in rows)


def requests_of(unit: dict) -> str:
    """Write the logged `/api/embed` requests, or that they were not kept."""
    count = unit.get("embed_requests")
    return "not kept" if count is None else str(count)


def first_two(unit: dict) -> list[dict]:
    """The rows of the first two repeats, the cells the rule counts."""
    return [r for r in unit["rows"] if r["turn"] < 2]


def budget_line(runs: dict) -> list[str]:
    """Apply the rule on the budget of 600 characters, when it was run."""
    if "format/e5_600" not in runs:
        return []
    short, long = runs["format/e5_600"], runs["format/e5"]
    right = hits(short["rows"])
    bar = 345
    ok = right >= bar and seconds_of(short) <= seconds_of(long)
    return [
        f"- Budget of 600: {right} of {len(short['rows'])} cells right "
        f"(the bar is {bar}), {seconds_of(short):.1f} s a CV against "
        f"{seconds_of(long):.1f} s at 1200: "
        + ("the budget comes down to 600." if ok else "the budget stays 1200.")
    ]


def verdict(runs: dict) -> list[str]:
    """Apply the rule written in the module docstring."""
    bge, five = runs["format/bge-m3"], runs["format/e5"]
    a, b = hits(first_two(bge)), hits(first_two(five))
    cut = 1 - seconds_of(five) / seconds_of(bge)
    accuracy_ok = len(first_two(bge)) == RULE_CELLS and b >= a - RULE_MISSED
    time_ok = cut >= RULE_SHARE
    return [
        f"- Accuracy, the first two repeats ({RULE_CELLS} cells): bge-m3 "
        f"{a}, e5 {b}; the rule allows e5 {RULE_MISSED} fewer: "
        f"{'holds' if accuracy_ok else 'fails'}.",
        f"- Time: {seconds_of(bge):.1f} s a CV with bge-m3, "
        f"{seconds_of(five):.1f} s with e5, {cut:.0%} shorter; the rule "
        f"needs {RULE_SHARE:.0%}: {'holds' if time_ok else 'fails'}.",
        "- Decision: "
        + (
            "e5 replaces bge-m3."
            if accuracy_ok and time_ok
            else "bge-m3 stays."
        ),
        *budget_line(runs),
    ]


def report() -> str:
    """Write the report of the kept units."""
    runs = load_runs()
    lines = [
        "# The retrieval embedding on the processor",
        "",
        "The same long CVs read in parts with `bge-m3` (through the model "
        "server, which swaps models) and with `multilingual-e5-small` "
        "(ONNX in this process, on the processor), one after the other in "
        "one session (`eval/embed_swap.py`). Dev side only, made-up "
        "English CVs.",
        "",
        "## Decision",
        "",
        *verdict(runs),
        "",
        "## Format set, long shapes, parts",
        "",
        "| Embedding | Cells right (Wilson) | Cells right, repeats 1-2 "
        "| Seconds a CV | Models seen loaded | `/api/embed` requests |",
        "|---|---|---:|---:|---|---:|",
    ]
    for name in ARMS:
        unit = runs[f"format/{name}"]
        first = first_two(unit)
        lines.append(
            f"| {name} | {retrieval_quality.right(unit['rows'])} "
            f"| {hits(first)}/{len(first)} | {seconds_of(unit):.1f} "
            f"| {', '.join(unit['models_seen'])} | {requests_of(unit)} |"
        )
    lines += ["", "By kind of requirement:", ""]
    kinds = ("direct", "synonym", "education", "years", "absent")
    lines += [
        "| Embedding | " + " | ".join(kinds) + " |",
        "|---|" + "---:|" * len(kinds),
    ]
    for name in ARMS:
        cells = []
        for kind in kinds:
            rows = [
                r for r in runs[f"format/{name}"]["rows"] if r["kind"] == kind
            ]
            cells.append(f"{hits(rows)}/{len(rows)}")
        lines.append(f"| {name} | " + " | ".join(cells) + " |")
    lines += [
        "",
        "## Ranking, long shapes (nDCG@5, order of the grades)",
        "",
        "| Shape | " + " | ".join(ARMS) + " |",
        "|---|" + "---|" * len(ARMS),
    ]
    for variant in retrieval_quality.LONG:
        cells = []
        for name in ARMS:
            part = [
                c
                for c in runs[f"rank/{name}"]["cvs"]
                if c["variant"] == variant and c["turn"] == 0
            ]
            ranked = sorted(part, key=lambda c: -c["score"])
            grades = [c["grade"] for c in ranked]
            cells.append(
                f"{metrics.ndcg_at_k(grades, 5):.3f} "
                f"({' '.join(str(g) for g in grades)})"
            )
        lines.append(f"| {variant} | " + " | ".join(cells) + " |")
    lines += ["", "## A CV past the window", ""]
    for name in ARMS:
        unit = runs[f"very_long/{name}"]
        lines.append(
            f"- {name}: {retrieval_quality.right(unit['rows'])} cells with "
            f"the expected status, {seconds_of(unit):.1f} s a CV, models "
            f"seen: {', '.join(unit['models_seen'])}, `/api/embed` "
            f"requests: {requests_of(unit)}."
        )
    lines += ["", *READING, ""]
    return "\n".join(lines)


READING: list[str] = [
    "Reading (2026-12-18, dev side, made-up English CVs):",
    "- e5 on the processor keeps the judgement and cuts the time. 234 of "
    "240 cells right in the first two repeats against 230 with bge-m3, "
    "351 of 360 against 345 over three; a CV costs 5.6 s against 16.4 s "
    "(66% shorter), a CV past the window 8.1 s against 29.5 s. The run of "
    "e5 was made twice and gave the same cells right (the first run "
    "5.1 s a CV).",
    "- The model swap is gone: with e5 the server never loads bge-m3 "
    "(`/api/ps` shows qwen3:8b only) and logged 0 `/api/embed` requests. "
    "The count of bge-m3's requests was not kept: the first run asked the "
    "log from a time without a zone and counted the earlier arms too, "
    "which showed e5 72 requests; the log read by minute shows none in the "
    "e5 stretches, and the e5 arms were run again with the time fixed.",
    "- The gain is in synonyms (72 of 72 against 66) and one ranking "
    "(long noisy, nDCG@5 1.000 against 0.964, two grades swapped). Years "
    "requirements are 63 of 72 with both: the years are counted in code "
    "and the lines the model reads do not decide them.",
    "- A budget of 600 characters reads fewer lines: 348 of 360 right, "
    "above the bar of 345 and 3 under e5 at 1200 (351), all 3 in the "
    "years kind (60 of 72), and 4.8 s a CV against 5.6 s. By the rule "
    "written before the run the budget comes down to 600. Three cells "
    "are inside the noise of a made-up set of 24 CVs, and the time "
    "gained is 0.8 s a CV; a reason to look at years requirements again "
    "on real CVs.",
    "- The application keeps the budget at 1200: the screen of 600 was "
    "passed, but three cells in the years kind for 0.8 s a CV is a small "
    "gain for a loss that 24 made-up CVs cannot rule out.",
    "- Limits: made-up English CVs, one machine; bge-m3 handles Turkish "
    "better in principle and e5-small is multilingual but was not "
    "measured on Turkish here; the bge-m3 arm ran on the version 19 "
    "judgement, the e5 arms on the same.",
]


def main(argv: list[str] | None = None) -> int:
    """Run or report."""
    cli = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    cli.add_argument("command", choices=("run", "report"))
    cli.add_argument("--again", action="store_true")
    cli.add_argument("--only", choices=ARMS, default=None)
    args = cli.parse_args(argv)
    if args.command == "run":
        return run(args.again, args.only)
    REPORT_PATH.write_text(report(), encoding="utf-8")
    print(f"wrote {REPORT_PATH}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
