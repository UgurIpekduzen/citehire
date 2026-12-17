"""The VRAM bill of the context window: weights, KV cache and their sum.

The application guards the window by counting tokens (`PromptTooLongError`)
and by refusing a CV that does not fit, but nobody had measured what a
window costs in GPU memory. The KV cache grows with the window and with the
number of parallel requests, and `qwen3:8b` and the OCR model do not stay in
the 12 GB together (Ollama swaps them, `OLLAMA_MAX_LOADED_MODELS` is 1).

This measures, for each model and a few window sizes, what Ollama reports
(`/api/ps`, `size_vram`) and what the GPU reports (`nvidia-smi`, the rise
over the memory used just before the load), and sets both next to the size
worked out from the model's own configuration:

    2 x layers x kv_heads x head_dim x window x bytes_per_value

The slope of the measured size over the window is the KV cache per token;
the intercept is the weights and the compute buffers. From these it says
which window sizes of the two models would fit in the GPU together.

What this does not do: it changes no setting of the server (the number of
parallel requests and the cache type are read from its start-up log, not
varied), loads the two models together only on paper (the server keeps one),
and measures this machine and this Ollama version only.

Run `uv run python -m eval.vram_budget run` (needs `task up` and the GPU,
about ten minutes), then `report`.
"""

import argparse
import json
import re
import statistics
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

import config
from eval import progress

RESULTS = Path(__file__).parent / "results"
RUNS_PATH = RESULTS / "vram_budget.json"
REPORT_PATH = RESULTS / "vram_budget.md"
MODELS = (config.LLM_MODEL, config.OCR_MODEL)
WINDOWS = (4096, 8192, 16384, 32768)
REPEATS = 3
# Seconds to wait after a load or an unload before the GPU is read, so
# the driver has released or taken the memory.
SETTLE_SECONDS = 3.0
# Words of a prompt that fills about this share of the window (about one
# token a word), to see whether the cache is taken at load or on use.
FILL_SHARE = 0.9
BYTES_F16 = 2
MIB = 1024 * 1024


def post(path: str, body: dict, timeout: float = 300) -> dict:
    """Send one JSON request to the model server and return the answer."""
    request = urllib.request.Request(
        config.OLLAMA_URL + path,
        data=json.dumps(body).encode(),
        headers={"Content-Type": "application/json"},
    )
    with urllib.request.urlopen(request, timeout=timeout) as response:
        return json.loads(response.read())


def loaded() -> list[dict]:
    """Return what the server holds in memory now."""
    with urllib.request.urlopen(config.OLLAMA_URL + "/api/ps") as response:
        return json.loads(response.read())["models"]


def gpu_used_mib() -> int:
    """Return the GPU memory in use, in MiB, as `nvidia-smi` reports."""
    out = subprocess.run(
        [
            "nvidia-smi",
            "--query-gpu=memory.used",
            "--format=csv,noheader,nounits",
        ],
        capture_output=True,
        text=True,
        check=True,
    ).stdout
    return int(out.strip().splitlines()[0])


def gpu_total_mib() -> int:
    """Return the GPU memory in all, in MiB."""
    out = subprocess.run(
        [
            "nvidia-smi",
            "--query-gpu=memory.total",
            "--format=csv,noheader,nounits",
        ],
        capture_output=True,
        text=True,
        check=True,
    ).stdout
    return int(out.strip().splitlines()[0])


def find_loaded(model: str) -> dict:
    """Return the entry of a model that is in memory.

    The server lists a model under its full name (`deepseek-ocr:latest`),
    so a name without a tag matches the entry with the tag `latest`.
    """
    names = {model, f"{model}:latest"}
    return next(m for m in loaded() if m["model"] in names)


def unload_all() -> None:
    """Drop every model from memory and wait until the GPU lets go."""
    for entry in loaded():
        post("/api/generate", {"model": entry["model"], "keep_alive": 0})
    deadline = time.monotonic() + 60
    while loaded() and time.monotonic() < deadline:
        time.sleep(1)
    time.sleep(SETTLE_SECONDS)


def kv_bytes(info: dict, window: int, parallel: int = 1) -> int:
    """Work out the KV cache of a model from its configuration.

    Args:
        info: `model_info` of `/api/show`.
        window: Tokens of the context window.
        parallel: Requests the server keeps a cache for at once.

    Returns:
        Bytes with 16-bit values for the keys and the values.
    """
    prefix = info["general.architecture"]
    layers = info[f"{prefix}.block_count"]
    heads = info[f"{prefix}.attention.head_count"]
    kv_heads = info.get(f"{prefix}.attention.head_count_kv", heads)
    width = info[f"{prefix}.embedding_length"]
    head_dim = info.get(f"{prefix}.attention.key_length", width // heads)
    return 2 * layers * kv_heads * head_dim * window * parallel * BYTES_F16


def server_setting(name: str) -> str:
    """Read one setting of the server from its start-up log."""
    out = subprocess.run(
        ["docker", "logs", "citehire-ollama-1"],
        capture_output=True,
        text=True,
    )
    for line in (out.stdout + out.stderr).splitlines():
        if "server config" in line:
            found = re.search(rf"\b{name}:(\S*)", line)
            return found.group(1) if found else ""
    return ""


def measure_load(model: str, window: int) -> dict:
    """Load a model at a window size from nothing and read its size."""
    unload_all()
    before = gpu_used_mib()
    started = time.monotonic()
    post(
        "/api/generate",
        {
            "model": model,
            "prompt": "",
            "keep_alive": "5m",
            "options": {"num_ctx": window},
        },
    )
    seconds = time.monotonic() - started
    time.sleep(SETTLE_SECONDS)
    entry = find_loaded(model)
    return {
        "model": model,
        "window": window,
        "seconds": seconds,
        "size_mib": entry["size"] / MIB,
        "vram_mib": entry["size_vram"] / MIB,
        "context": entry.get("context_length"),
        "gpu_rise_mib": gpu_used_mib() - before,
    }


def measure_fill(model: str, window: int) -> dict:
    """Send a prompt that fills the window and see whether memory grows."""
    words = int(window * FILL_SHARE)
    prompt = " ".join(["word"] * words)
    before = gpu_used_mib()
    post(
        "/api/generate",
        {
            "model": model,
            "prompt": prompt,
            "stream": False,
            "options": {"num_ctx": window, "num_predict": 1},
        },
    )
    time.sleep(SETTLE_SECONDS)
    entry = find_loaded(model)
    return {
        "window": window,
        "words": words,
        "gpu_change_mib": gpu_used_mib() - before,
        "vram_mib": entry["size_vram"] / MIB,
    }


def run_all() -> int:
    """Measure every model and window and keep the results."""
    unload_all()
    idle = gpu_used_mib()
    total = gpu_total_mib()
    info = {m: post("/api/show", {"model": m})["model_info"] for m in MODELS}
    rows = []
    started = time.monotonic()
    units = len(MODELS) * len(WINDOWS) * REPEATS
    for model in MODELS:
        for window in WINDOWS:
            for _ in range(REPEATS):
                rows.append(measure_load(model, window))
                progress.show("vram", len(rows), units, started)
    fill = None
    if config.LLM_MODEL in MODELS:
        post(
            "/api/generate",
            {
                "model": config.LLM_MODEL,
                "prompt": "",
                "keep_alive": "5m",
                "options": {"num_ctx": config.LLM_CONTEXT_LENGTH},
            },
        )
        time.sleep(SETTLE_SECONDS)
        fill = measure_fill(config.LLM_MODEL, config.LLM_CONTEXT_LENGTH)
    unload_all()
    record = {
        "date": time.strftime("%Y-%m-%d"),
        "ollama": config.OLLAMA_VERSION,
        "gpu_total_mib": total,
        "gpu_idle_mib": idle,
        "parallel": server_setting("OLLAMA_NUM_PARALLEL"),
        "max_loaded": server_setting("OLLAMA_MAX_LOADED_MODELS"),
        "flash_attention": server_setting("OLLAMA_FLASH_ATTENTION"),
        "cache_type": server_setting("OLLAMA_KV_CACHE_TYPE"),
        "configured_window": config.LLM_CONTEXT_LENGTH,
        "info": info,
        "rows": rows,
        "fill": fill,
    }
    RUNS_PATH.write_text(json.dumps(record, indent=1) + "\n", "utf-8")
    return 0


def by_cell(rows: list[dict]) -> dict[tuple[str, int], list[dict]]:
    """Group the measured rows by model and window."""
    cells: dict[tuple[str, int], list[dict]] = {}
    for row in rows:
        cells.setdefault((row["model"], row["window"]), []).append(row)
    return cells


def slope_mib_per_ktoken(points: list[tuple[int, float]]) -> float:
    """Fit a line through (window, MiB) points; return MiB per 1000 tokens.

    Raises:
        ValueError: If fewer than two different windows are given.
    """
    windows = [w for w, _ in points]
    if len(set(windows)) < 2:
        raise ValueError("need two different windows")
    mean_w = statistics.mean(windows)
    mean_s = statistics.mean(s for _, s in points)
    num = sum((w - mean_w) * (s - mean_s) for w, s in points)
    den = sum((w - mean_w) ** 2 for w in windows)
    return num / den * 1000


def span(values: list[float]) -> str:
    """Write the mean of a few values with the lowest and the highest."""
    return (
        f"{statistics.mean(values):.0f} ({min(values):.0f}-{max(values):.0f})"
    )


def report() -> str:
    """Write the report from the saved measurement and return its text."""
    record = json.loads(RUNS_PATH.read_text(encoding="utf-8"))
    cells = by_cell(record["rows"])
    parallel = int(record["parallel"] or 1)
    lines = [
        "# VRAM bill of the context window",
        "",
        f"Measured on {record['date']} with Ollama {record['ollama']} on "
        f"a GPU of {record['gpu_total_mib']} MiB "
        f"({record['gpu_idle_mib']} MiB in use with nothing loaded). Each "
        f"row is {REPEATS} loads from nothing (the model is dropped first). "
        "`size` is what Ollama reports for the model; `in GPU` is the part "
        "of it in GPU memory; `GPU rise` is `nvidia-smi` after the load "
        "minus before it. Numbers are MiB, mean with lowest and highest.",
        "",
        "Server settings read from its start-up log: parallel requests "
        f"{record['parallel'] or 'not set'}, models kept at once "
        f"{record['max_loaded']}, flash attention "
        f"{record['flash_attention']}, cache type "
        f"{record['cache_type'] or 'default (16-bit)'}. The configured "
        f"window is {record['configured_window']} tokens.",
        "",
        "| Model | Window | Context reported | Size | In GPU | GPU rise "
        "| KV by formula |",
        "|---|---|---|---|---|---|---|",
    ]
    for (model, window), rows in cells.items():
        theory = kv_bytes(record["info"][model], window, parallel) / MIB
        lines.append(
            f"| {model} | {window} | {rows[0]['context']} "
            f"| {span([r['size_mib'] for r in rows])} "
            f"| {span([r['vram_mib'] for r in rows])} "
            f"| {span([r['gpu_rise_mib'] for r in rows])} "
            f"| {theory:.0f} |"
        )
    lines += ["", "## KV cache per token", ""]
    lines += [
        "| Model | Measured MiB per 1000 tokens | Formula MiB per 1000 "
        "tokens | Weights and buffers at window 0 (MiB) |",
        "|---|---|---|---|",
    ]
    fits: dict[str, tuple[float, float]] = {}
    for model in MODELS:
        points = [
            (window, statistics.mean(r["vram_mib"] for r in rows))
            for (m, window), rows in cells.items()
            if m == model
            and all(r["size_mib"] - r["vram_mib"] < 1 for r in rows)
            and rows[0]["context"] == window
        ]
        if len(points) < 2:
            continue
        slope = slope_mib_per_ktoken(points)
        mean_w = statistics.mean(w for w, _ in points)
        mean_s = statistics.mean(s for _, s in points)
        base = mean_s - slope * mean_w / 1000
        fits[model] = (slope, base)
        theory = kv_bytes(record["info"][model], 1000, parallel) / MIB
        lines.append(f"| {model} | {slope:.1f} | {theory:.1f} | {base:.0f} |")
    lines.append("")
    lines.append(
        "The line is fitted through the windows that sit wholly in the "
        "GPU and that the server really gave (a window above the model's "
        "own limit is cut to it, as the context column shows). A window "
        "that spills into main memory is left out and listed below."
    )
    spilled = [
        f"{m} at {w}"
        for (m, w), rows in cells.items()
        if any(r["size_mib"] - r["vram_mib"] >= 1 for r in rows)
    ]
    lines.append(
        "Windows that did not sit wholly in the GPU: "
        + (", ".join(spilled) if spilled else "none")
        + "."
    )
    if record["fill"]:
        fill = record["fill"]
        lines += [
            "",
            "## Is the cache taken at load or on use?",
            "",
            f"After a prompt of {fill['words']} words in a window of "
            f"{fill['window']} the GPU memory changed by "
            f"{fill['gpu_change_mib']:+d} MiB (the model's size in GPU "
            f"{fill['vram_mib']:.0f} MiB).",
        ]
    free = record["gpu_total_mib"] - record["gpu_idle_mib"]
    lines += [
        "",
        "## Do the two models fit together?",
        "",
        f"The GPU has {free} MiB free with nothing loaded. The sum is "
        "worked out from the measured sizes in GPU, not tried (the server "
        "keeps one model).",
        "",
        "| Language model window | OCR window | Sum (MiB) | Left (MiB) "
        "| Fits |",
        "|---|---|---|---|---|",
    ]
    llm, ocr = MODELS
    for wl in WINDOWS:
        for wo in WINDOWS:
            if cells.get((ocr, wo), [{}])[0].get("context") != wo:
                continue
            a = [r["vram_mib"] for r in cells.get((llm, wl), [])]
            b = [r["vram_mib"] for r in cells.get((ocr, wo), [])]
            if not a or not b:
                continue
            total = statistics.mean(a) + statistics.mean(b)
            lines.append(
                f"| {wl} | {wo} | {total:.0f} | {free - total:.0f} | "
                f"{'yes' if total < free else 'no'} |"
            )
    lines += [
        "",
        "## Reading",
        "",
        "- The formula holds for the language model: 142.5 MiB measured "
        "against 140.6 for each 1000 tokens, 1.4% apart. At the "
        "configured window of 8192 tokens the model takes 6308 MiB, of "
        "which the KV cache is 1152 (18%) and the weights and compute "
        "buffers the rest.",
        "- The cache is taken when the model loads, not when a prompt "
        "fills it: a prompt of 7372 words changed the GPU memory by 10 MiB.",
        "- The OCR model is mostly weights, 9282 to 9608 MiB in all, and its "
        "window is cut to 8192 whatever is asked. Its KV figure rests on "
        "two windows only and is 36% over the formula, which is made for "
        "plain attention; treat it as a rough number.",
        "- The two models do not fit together at any window. The smallest "
        "pair is 15010 MiB against 11539 free. Even with no KV cache at "
        "all, the pair at the configured windows would be about 14100 MiB. So "
        "the cache is not why they swap, and a cache kept in 8 bits "
        "(half the size) would give back only about 576 MiB at 8192: the "
        "swap stays whatever the cache type.",
        "- Memory is not what limits the window: with the OCR model "
        "dropped, the language model alone would fit 16384 tokens in "
        "7484 MiB and 32768 in 9812 MiB. The window of 8192 is a "
        "choice made for a fixed, verified limit; speed and quality at a "
        "larger window were not measured here.",
        "- `nvidia-smi` shows 210 to 390 MiB less of a rise than the size "
        "Ollama reports; the sums above use Ollama's number.",
    ]
    lines += [
        "",
        "## Limits",
        "",
        "- One machine, one Ollama version; the sizes move with the "
        "version and the driver.",
        "- The number of parallel requests and the cache type were read, "
        "not varied: a change needs a restart of the server.",
        "- The sum for the two models is arithmetic. A real load of both "
        "needs `OLLAMA_MAX_LOADED_MODELS` of 2, and the compute buffers "
        "of the second model may not add the way weights do.",
        "",
    ]
    text = "\n".join(lines)
    REPORT_PATH.write_text(text, encoding="utf-8")
    return text


def main(argv: list[str] | None = None) -> int:
    """Run the measurement (`run`) or write the report (`report`)."""
    cli = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    cli.add_argument("command", choices=("run", "report"))
    args = cli.parse_args(argv)
    if args.command == "run":
        return run_all()
    print(report())
    return 0


if __name__ == "__main__":
    sys.exit(main())
