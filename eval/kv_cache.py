"""Does a smaller KV cache or flash attention change the judgement?

The language model's KV cache is 1152 MiB of its 6308 MiB at the 8192
window (`eval/results/vram_budget.md`). Ollama can keep it in 8 bits
(`OLLAMA_KV_CACHE_TYPE=q8_0`) when flash attention is on
(`OLLAMA_FLASH_ATTENTION=1`); the server of this project sets neither.
Found on 2026-12-17 in its log: with the variable unset (it prints
`false`) Ollama 0.24.0 still writes "enabling flash attention" and loads
qwen3:8b with `FlashAttention:Enabled`, so flash attention is already on
for the language model and the first plan (to try it) is moot. Three
settings are compared, each a restart of the server with its own
environment:

- `default`: both variables unset, the setting of today (flash attention
  chosen by the server, cache f16);
- `fa_f16`: flash attention set on, cache f16. The same in effect as
  `default`, so the difference between the two is the noise of a run;
- `fa_q8`: flash attention on, cache q8_0, the only real change.

For each setting the run keeps: what the server says it runs with and what
it logged when it loaded the model (a setting the model does not support can
be dropped silently); the memory of both models; the time of a long prompt
the cache cannot help; the reading of image-only PDFs by the OCR model
(errors and word match); and the three judgement sets of `eval/field_order.py`
with the order the application uses (dev ranking examples, probes, format
set), so quality is compared on the same examples and repeats as before.

Rule for the decision, fixed before the first run (2026-12-17). The memory
saving alone is not a reason: the two models do not fit together at any
window and the language model alone fits a window of 32768
(`vram_budget.md`), so memory is not what is short. A setting becomes the
default only if (1) quality holds: nDCG@5 within 0.02 of the default (the
noise of `config.MEASURE_NOISE`), the format set loses at most 6 cells of
576, the probes at most 1 cell, no OCR error and a word match no lower by
more than 0.005; and (2) it is faster: seconds a CV at least 5% lower. If
quality holds and it is not faster, the result is written as a limit.

What this does not do: it reads the dev side only; it measures one machine
and one server version; it does not try q4_0; and the judgement cache is not
involved (the runs call the judgement directly).

Each setting is run on its own with the server restarted in between:
`uv run python -m eval.kv_cache run --setting NAME` (needs `task up`, the
GPU, about 40 minutes), then `report`.
"""

import argparse
import json
import re
import statistics
import subprocess
import sys
from pathlib import Path

import config
from eval import (
    field_order,
    format_pdf,
    metrics,
    vram_budget,
)

RESULTS = Path(__file__).parent / "results"
RUNS_PATH = RESULTS / "kv_cache.json"
REPORT_PATH = RESULTS / "kv_cache.md"
CONTAINER = "citehire-ollama-1"
# What each setting must show in the server's own start-up line.
SETTINGS = {
    "default": {"flash": "false", "kv": ""},
    "fa_f16": {"flash": "true", "kv": "f16"},
    "fa_q8": {"flash": "true", "kv": "q8_0"},
}
REPEAT = 2
SPEED_PROMPTS = 5
SPEED_WORDS = 4000
OCR_ITEMS = 6
NOISE = 0.02
FORMAT_LOSS = 6
PROBE_LOSS = 1
WORD_MATCH_LOSS = 0.005
FASTER = 0.05


def logs() -> str:
    """Return everything the server container has logged."""
    out = subprocess.run(
        ["docker", "logs", CONTAINER], capture_output=True, text=True
    )
    return out.stdout + out.stderr


def last_start(text: str) -> str:
    """Return the log from the last start of the server."""
    at = text.rfind("server config")
    return text[text.rfind("\n", 0, at) + 1 :] if at >= 0 else text


def config_value(line: str, name: str) -> str:
    """Read one setting from the server's start-up line."""
    found = re.search(rf"\b{name}:(\S*)", line)
    return found.group(1) if found else ""


def server_report() -> dict:
    """Read the setting the server runs with and what its load logged."""
    started = last_start(logs())
    config_line = next(
        (x for x in started.splitlines() if "server config" in x), ""
    )

    loading = [
        line.split("msg=")[-1][:160]
        for line in started.splitlines()
        if re.search(r"flash|kv cache|KV self|type_k|cache_type", line, re.I)
    ]
    return {
        "flash": config_value(config_line, "OLLAMA_FLASH_ATTENTION"),
        "kv": config_value(config_line, "OLLAMA_KV_CACHE_TYPE"),
        "loading": loading[-6:],
    }


def effective_flash() -> str:
    """Return the flash attention state of the last load of the LLM."""
    found = re.findall(
        r"FlashAttention:(\w+) KvSize:\d+ KvCacheType:(\S*) .*?GPULayers:37",
        last_start(logs()),
    )
    return " ".join(found[-1]) if found else "unknown"


def speed(model: str) -> dict:
    """Time long prompts of fresh text, so no cache can answer for them."""
    rows = []
    for number in range(SPEED_PROMPTS):
        words = [f"unit{number}"] + [
            f"term{(i * 7 + number) % 997}" for i in range(SPEED_WORDS)
        ]
        answer = vram_budget.post(
            "/api/generate",
            {
                "model": model,
                "prompt": " ".join(words),
                "stream": False,
                "options": {"num_ctx": 8192, "num_predict": 8, "seed": 0},
            },
        )
        rows.append(
            {
                "tokens": answer["prompt_eval_count"],
                "prompt_s": answer["prompt_eval_duration"] / 1e9,
                "eval_s": answer["eval_duration"] / 1e9,
                "out": answer["eval_count"],
            }
        )
    # The first call may still load the model; it is kept but not counted.
    counted = rows[1:]
    return {
        "rows": rows,
        "tokens_per_s_prompt": statistics.mean(
            r["tokens"] / r["prompt_s"] for r in counted
        ),
        "tokens_per_s_out": statistics.mean(
            r["out"] / r["eval_s"] for r in counted if r["eval_s"]
        ),
    }


def ocr_check() -> dict:
    """Read image-only PDFs with the OCR model and count errors."""
    items = format_pdf.wanted_items()[:OCR_ITEMS]
    read = format_pdf.read_all(items)
    rows = format_pdf.fidelity(items, read)
    return {
        "pdfs": len(rows),
        "errors": sum(bool(r["error"]) for r in rows),
        "token_f1": statistics.mean(r["token_f1"] for r in rows),
        "line_recall": statistics.mean(r["line_recall"] for r in rows),
        "seconds": statistics.mean(r["seconds"] for r in rows),
    }


def load_runs() -> dict:
    """Read the settings kept so far."""
    if RUNS_PATH.exists():
        return json.loads(RUNS_PATH.read_text(encoding="utf-8"))
    return {}


def save(runs: dict) -> None:
    """Keep the runs on disk."""
    RUNS_PATH.write_text(
        json.dumps(runs, ensure_ascii=False, indent=1), encoding="utf-8"
    )


def run(name: str) -> int:
    """Measure one setting; the server must already run with it."""
    wanted = SETTINGS[name]
    server = server_report()
    if (server["flash"], server["kv"]) != (wanted["flash"], wanted["kv"]):
        print(f"the server runs with {server}, not {wanted}: restart it")
        return 2
    runs = load_runs()
    unit: dict = {"server": server, "repeat": REPEAT}
    print(f"setting {name}: {server}", flush=True)
    unit["vram_llm"] = vram_budget.measure_load(config.LLM_MODEL, 8192)
    unit["loading"] = server_report()["loading"]
    unit["effective"] = effective_flash()
    print(f"  memory {unit['vram_llm']['vram_mib']:.0f} MiB", flush=True)
    unit["speed"] = speed(config.LLM_MODEL)
    print(
        f"  speed {unit['speed']['tokens_per_s_prompt']:.0f} t/s", flush=True
    )
    unit["ocr"] = ocr_check()
    unit["vram_ocr"] = vram_budget.measure_load(config.OCR_MODEL, 8192)
    print(f"  ocr {unit['ocr']}", flush=True)
    for part in field_order.SETS:
        print(f"\n{part}", flush=True)
        unit[part] = field_order.RUNNERS[part]("status_first", REPEAT)
        runs[name] = unit
        save(runs)
    print("\ndone", flush=True)
    return 0


def format_total(unit: dict) -> tuple[int, int]:
    """Count the format cells with the expected status."""
    return field_order.accuracy(unit["format"]["rows"])


def report() -> str:
    """Write the report of the kept settings."""
    runs = load_runs()
    names = [n for n in SETTINGS if n in runs]
    lines = [
        "# KV cache type and flash attention",
        "",
        "Three settings of the model server, each run on its own after a "
        "restart (`eval/kv_cache.py`): the server of today, flash attention "
        "on with an f16 cache, and flash attention on with a q8_0 cache. "
        "Dev side only, the plain judge in the order the application uses, "
        f"repeat {REPEAT}.",
        "",
        "## What the server ran with",
        "",
        "| Setting | Flash attention | Cache type | At load (LLM) "
        "| Load log |",
        "|---|---|---|---|---|",
    ]
    for name in names:
        s = runs[name]["server"]
        log = "; ".join(runs[name]["loading"][-2:]) or "none"
        lines.append(
            f"| {name} | {s['flash'] or 'unset'} | {s['kv'] or 'unset'} "
            f"| {runs[name]['effective']} | {log} |"
        )
    lines += [
        "",
        "## Memory and speed",
        "",
        "| Setting | qwen3:8b MiB | OCR MiB | Prompt tokens/s | "
        "Answer tokens/s | Seconds a CV |",
        "|---|---:|---:|---:|---:|---:|",
    ]
    for name in names:
        u = runs[name]
        lines.append(
            f"| {name} | {u['vram_llm']['vram_mib']:.0f} "
            f"| {u['vram_ocr']['vram_mib']:.0f} "
            f"| {u['speed']['tokens_per_s_prompt']:.0f} "
            f"| {u['speed']['tokens_per_s_out']:.1f} "
            f"| {u['ranking']['seconds_per_cv']:.2f} |"
        )
    lines += [
        "",
        "## OCR reading of image-only PDFs",
        "",
        "| Setting | PDFs | Errors | Word match | Line recall | Seconds |",
        "|---|---:|---:|---:|---:|---:|",
    ]
    for name in names:
        o = runs[name]["ocr"]
        lines.append(
            f"| {name} | {o['pdfs']} | {o['errors']} | {o['token_f1']:.4f} "
            f"| {o['line_recall']:.4f} | {o['seconds']:.1f} |"
        )
    lines += [
        "",
        "## Quality",
        "",
        "| Setting | nDCG@5 | Range | P@5 | R@5 | Probes | Format set |",
        "|---|---:|---|---:|---:|---|---:|",
    ]
    for name in names:
        u = runs[name]
        s = metrics.summarize(u["ranking"]["ndcg"])
        cut = u["ranking"]["cut"]
        right, total = format_total(u)
        lines.append(
            f"| {name} | {s.mean:.3f} | {s.low:.3f}-{s.high:.3f} "
            f"| {cut['P@5']:.3f} | {cut['R@5']:.3f} "
            f"| {u['probes']['right']}/{u['probes']['total']} "
            f"| {right}/{total} |"
        )
    if "default" in runs:
        lines += ["", "Cells with another status than the default:", ""]
        base = runs["default"]
        for name in names:
            if name == "default":
                continue
            u = runs[name]
            r, _, _ = field_order.differing(
                base["ranking"]["cells"], u["ranking"]["cells"]
            )
            f, f_all, _ = field_order.differing(
                field_order.format_cells(base["format"]),
                field_order.format_cells(u["format"]),
            )
            p, p_all, _ = field_order.differing(
                base["probes"]["given"], u["probes"]["given"]
            )
            lines.append(
                f"- {name}: ranking {r} of {len(u['ranking']['cells'])}, "
                f"format {f} of {f_all}, probes {p} of {p_all}."
            )
        lines += ["", "## Decision (rule fixed before the first run)", ""]
        lines += verdicts(runs)
    lines += ["", "## Reading", "", *READING, ""]
    return "\n".join(lines)


def verdicts(runs: dict) -> list[str]:
    """Apply the fixed rule to each setting against the default."""
    base = runs["default"]
    out = []
    for name in SETTINGS:
        if name == "default" or name not in runs:
            continue
        u = runs[name]
        d_ndcg = u["ranking"]["ndcg"], base["ranking"]["ndcg"]
        shift = statistics.mean(d_ndcg[0]) - statistics.mean(d_ndcg[1])
        lost_format = format_total(base)[0] - format_total(u)[0]
        lost_probes = base["probes"]["right"] - u["probes"]["right"]
        ocr_drop = base["ocr"]["token_f1"] - u["ocr"]["token_f1"]
        quality = (
            abs(shift) <= NOISE
            and lost_format <= FORMAT_LOSS
            and lost_probes <= PROBE_LOSS
            and u["ocr"]["errors"] == 0
            and ocr_drop <= WORD_MATCH_LOSS
        )
        saved = 1 - (
            u["ranking"]["seconds_per_cv"] / base["ranking"]["seconds_per_cv"]
        )
        faster = saved >= FASTER
        word = "becomes the default" if quality and faster else "stays out"
        out.append(
            f"- {name}: nDCG@5 {shift:+.3f}, format cells lost "
            f"{lost_format} (a negative number is a gain), probes lost "
            f"{lost_probes}, OCR word match "
            f"{-ocr_drop:+.4f}, errors {u['ocr']['errors']}: quality "
            f"{'holds' if quality else 'does not hold'}; seconds a CV "
            f"{saved:+.2%} faster: **{word}**."
        )
    return out


READING: list[str] = [
    "Reading (2026-12-17, one run of each setting after a restart):",
    "- Flash attention was already on. With the variables unset the "
    "server logs `FlashAttention:Enabled` for qwen3:8b, so `fa_f16` is the "
    "same setting by another name. It is a control: it changed 0 of 888 "
    "ranking cells, 0 of 240 format cells and 0 of 29 probe cells, and "
    "its seconds a CV differ from the default by 3.9% with nothing "
    "changed. That is the size of the run-to-run noise in time.",
    "- q8_0 halves the cache (1.1 GiB to 612 MiB) and takes 508 MiB off "
    "the language model (6308 to 5800 MiB) and 311 MiB off the OCR "
    "model. The OCR model reads the same: no error, the same word match "
    "(0.9987) on 12 image-only PDFs.",
    "- Quality holds by the rule fixed in advance: nDCG@5 0.979 against "
    "0.988 (inside both ranges, -0.009 under the 0.02 margin), the format "
    "set 566 against 564 of 576, probes 46 of 58 both. But q8_0 is a real "
    "change of answers where `fa_f16` is not: 18 of 887 ranking cells "
    "have another status (2%).",
    "- Speed does not clear the bar: seconds a CV 3.56 against 3.74, "
    "4.97% faster, a hair under the 5% fixed in advance and no more than "
    "the 3.9% by which the identical control moved the other way. Writing "
    "an answer is slower (40 against 50 tokens/s), the prompt about the "
    "same (1583 against 1623 tokens/s), and a CV's judgement is mostly "
    "prompt.",
    "- Decision: no change. q8_0 is not adopted. The memory it frees is "
    "not what is short: the two models do not fit together at any window "
    "and the language model alone fits a window of 32768 "
    "(`vram_budget.md`). The server keeps both variables unset, so the "
    "judgement stamp, the Compose file and the README stay as they are.",
    "- Limits: one machine and one server version (Ollama 0.24.0); one "
    "run of each setting, so the time of a CV has a noise of about 4%; "
    "dev side only; q4_0 and other cache types were not tried.",
]


def main(argv: list[str] | None = None) -> int:
    """Run one setting or write the report."""
    cli = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    cli.add_argument("command", choices=("run", "report"))
    cli.add_argument("--setting", choices=list(SETTINGS))
    args = cli.parse_args(argv)
    if args.command == "run":
        if not args.setting:
            cli.error("run needs --setting")
        return run(args.setting)
    REPORT_PATH.write_text(report(), encoding="utf-8")
    print(f"wrote {REPORT_PATH}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
