"""Measure the name tagger on the processor and on the GPU.

The tagger runs as a server of its own (`task tagger`). This module is its
client for a measurement: it sends the texts of the trial (`eval/ner_trial.py`
wrote them: 464 CVs after the identity rules, made up) one at a time, keeps
the seconds each took and the text that comes out after the cuts, and reads
how much of the GPU memory the machine uses and how much of it the language
models of Ollama hold. Run once with the server on the processor and once on
the GPU, then `report` compares the two.

Three questions:

- are the cuts the same on both devices (a different number format can move
  a score across the threshold);
- how many seconds a CV takes on each;
- does the tagger on the GPU leave room for the language model (qwen3:8b) and
  for the reading model (DeepSeek-OCR), which Ollama already swaps because
  the two do not fit together: a model that no longer fits entirely in the
  GPU runs partly on the processor and slowly.

What this does not do: start or stop the server (the person running the
measurement does, so the two devices are measured by the same code), or say
anything about another machine.

Run `uv run python -m eval.tagger_device run --label cpu` against a server
started with `task tagger -- --device cpu`, the same with `--label cuda` and
`task tagger`, then `report`.
"""

import argparse
import hashlib
import json
import statistics
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

import config
from src.identity import tagger

HERE = Path(__file__).parent
INPUTS = HERE.parent / "data" / "ner-trial" / "inputs.json"
RESULTS = HERE / "results"
REPORT_PATH = RESULTS / "tagger_device.md"
OLLAMA = "http://127.0.0.1:11434"
QUESTION_MODEL = config.LLM_MODEL
OCR_MODEL = config.OCR_MODEL


def runs_path(label: str) -> Path:
    """Where the measurement of one device is kept."""
    return RESULTS / f"tagger_device_{label}.json"


def gpu_used_mib() -> int:
    """The GPU memory in use on the machine, in MiB."""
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


def ollama_models() -> list[dict]:
    """The models Ollama holds now, with the part of each that sits in VRAM."""
    with urllib.request.urlopen(f"{OLLAMA}/api/ps", timeout=10) as reply:
        found = json.loads(reply.read())["models"]
    return [
        {
            "name": m["name"],
            "size_gb": round(m["size"] / 1e9, 2),
            "vram_gb": round(m.get("size_vram", 0) / 1e9, 2),
        }
        for m in found
    ]


def load_ollama(model: str) -> None:
    """Ask Ollama to load a model and keep it for a few minutes."""
    body = json.dumps({"model": model, "keep_alive": "10m"}).encode()
    request = urllib.request.Request(
        f"{OLLAMA}/api/generate",
        data=body,
        headers={"content-type": "application/json"},
        method="POST",
    )
    urllib.request.urlopen(request, timeout=300).read()


def digest(text: str) -> str:
    """A short digest of a text, to compare two runs without keeping it."""
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]


def run(label: str, limit: int) -> int:
    """Send the trial texts to the running server and keep the outcome."""
    cases = json.loads(INPUTS.read_text(encoding="utf-8"))["cases"][:limit]
    before = gpu_used_mib()
    seconds, cuts = [], {}
    tagger.ask(cases[0]["after_rules"])
    for case in cases:
        started = time.perf_counter()
        spans = tagger.ask(case["after_rules"])
        seconds.append(time.perf_counter() - started)
        cuts[case["id"]] = digest(
            tagger.cut(case["after_rules"], spans, config.TAGGER_THRESHOLD)
        )
    result = {
        "label": label,
        "texts": len(cases),
        "mean_seconds": statistics.mean(seconds),
        "median_seconds": statistics.median(seconds),
        "p95_seconds": sorted(seconds)[int(0.95 * len(seconds))],
        "gpu_used_before_mib": before,
        "gpu_used_after_mib": gpu_used_mib(),
        "ollama": ollama_models(),
        "cuts": cuts,
    }
    runs_path(label).write_text(json.dumps(result, indent=1), encoding="utf-8")
    print(
        f"{label}: {len(cases)} texts, mean {result['mean_seconds']:.3f} s, "
        f"GPU {result['gpu_used_after_mib']} MiB, ollama {result['ollama']}"
    )
    return 0


def snapshot(label: str) -> int:
    """Write down the GPU memory and Ollama's models under a label."""
    path = RESULTS / "tagger_device_memory.json"
    data = json.loads(path.read_text()) if path.exists() else {}
    data[label] = {"gpu_used_mib": gpu_used_mib(), "ollama": ollama_models()}
    path.write_text(json.dumps(data, indent=1), encoding="utf-8")
    print(label, data[label])
    return 0


def report() -> int:
    """Compare the two devices and write the result."""
    cpu = json.loads(runs_path("cpu").read_text(encoding="utf-8"))
    gpu = json.loads(runs_path("cuda").read_text(encoding="utf-8"))
    differ = [i for i in cpu["cuts"] if cpu["cuts"][i] != gpu["cuts"].get(i)]
    lines = [
        "# Name tagger: processor and GPU",
        "",
        f"{cpu['texts']} made-up CVs after the identity rules, sent one at a "
        "time to the tagger server (threshold "
        f"{config.TAGGER_THRESHOLD}), first request not counted.",
        "",
        "| Device | Mean | Median | 95th percentile | GPU memory used after |",
        "|---|---|---|---|---|",
    ]
    for row in (cpu, gpu):
        lines.append(
            f"| {row['label']} | {row['mean_seconds']:.3f} s "
            f"| {row['median_seconds']:.3f} s | {row['p95_seconds']:.3f} s "
            f"| {row['gpu_used_after_mib']} MiB |"
        )
    lines += [
        "",
        "The memory column is the whole GPU: the run on the processor was "
        "made while the reading model was loaded, so its figure is not the "
        "tagger's (the tagger on the GPU holds about 1.3 to 1.4 GB: moments "
        "4 to 6 below).",
        "",
        f"Text after the cuts differs on {len(differ)} of {cpu['texts']} "
        "CVs" + (": " + ", ".join(differ[:10]) if differ else "."),
        "",
    ]
    memory = RESULTS / "tagger_device_memory.json"
    if memory.exists():
        data = json.loads(memory.read_text(encoding="utf-8"))
        lines += [
            "## Memory next to the language models",
            "",
            "| Moment | GPU memory used | Held by Ollama (in VRAM / size) |",
            "|---|---|---|",
        ]
        for name, row in data.items():
            held = (
                "; ".join(
                    f"{m['name']} {m['vram_gb']} / {m['size_gb']} GB"
                    for m in row["ollama"]
                )
                or "none"
            )
            lines.append(f"| {name} | {row['gpu_used_mib']} MiB | {held} |")
        lines.append("")
    lines += [
        "## Limits",
        "",
        "- One machine (RTX 3060, 12 GB), one run for each device.",
        "- Made-up CVs; the length of a real CV and the load of a real day "
        "differ.",
        "- Seconds include the local HTTP round trip.",
        "",
    ]
    REPORT_PATH.write_text("\n".join(lines), encoding="utf-8")
    print(f"wrote {REPORT_PATH}")
    return 0


def main(argv: list[str] | None = None) -> int:
    """Run a measurement, take a memory snapshot or write the report."""
    cli = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    cli.add_argument("command", choices=("run", "snapshot", "load", "report"))
    cli.add_argument("--label", default="cpu")
    cli.add_argument("--limit", type=int, default=464)
    cli.add_argument("--model", default=QUESTION_MODEL)
    args = cli.parse_args(argv)
    if args.command == "run":
        return run(args.label, args.limit)
    if args.command == "snapshot":
        return snapshot(args.label)
    if args.command == "load":
        load_ollama(args.model)
        return 0
    return report()


if __name__ == "__main__":
    sys.exit(main())
