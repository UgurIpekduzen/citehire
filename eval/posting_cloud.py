"""Measure the requirement extraction with cloud models, to compare them.

The local model skips names of a list on some postings, and this module
tells whether a cloud model reads them. It runs the same extraction, with
the same checks of quotes and protected words, and only the model differs.
Every text goes through the cloud gate as a published job advertisement
for the purpose "eval", so it is scanned for identity values first; a
posting the scan stops is left out and named, never changed to pass.

What it does not do: send a CV, write to the measure history, or make the
application use a cloud model. The file given with `--path` holds the
postings (git-ignored real ones); the answers' skill names are written
next to it with `--save`.

Needs `DATA_MODE=demo` and the key of the provider:
`task eval-posting-cloud -- --path FILE --provider gemini`.
"""

import argparse
import json
import os
import sys
from pathlib import Path

import httpx

import config
from eval import attacker, judge, postings, run_extraction
from src.cloud_reading import CloudChat
from src.guardrails.cloud_gate import CloudGate, CloudRefusedError
from src.knowledge import job_posting

PROVIDERS = {
    "openai": (
        attacker.AttackerClient,
        config.EVAL_ATTACKER_MODEL,
        "EVAL_OPENAI_API_KEY",
    ),
    "gemini": (
        judge.GeminiClient,
        config.EVAL_JUDGE_MODEL,
        "EVAL_GEMINI_API_KEY",
    ),
}


# A long posting took a cloud model over the judge's 90 seconds (2026-12-08).
TIMEOUT = 300.0


def measure(
    chat: CloudChat, examples: list[postings.PostingExample]
) -> tuple[list[run_extraction.Outcome], dict, dict[str, str]]:
    """Extract every posting once.

    Returns:
        The outcomes, the items found by posting and the reason each left
        out posting was not measured.
    """
    outcomes, found, left_out = [], {}, {}
    for number, example in enumerate(examples, 1):
        try:
            result = job_posting.extract(example.text, chat=chat)
        except CloudRefusedError as error:
            left_out[example.id] = str(error)
        except (
            judge.JudgeError,
            job_posting.ExtractionError,
            httpx.HTTPError,
        ) as error:
            left_out[example.id] = f"{type(error).__name__}: {error}"
        else:
            outcomes.append(run_extraction.match(result, example))
            found[example.id] = [
                [item.skill, item.importance] for item in result.requirements
            ]
        print(f"postings {number}/{len(examples)}", flush=True)
    return outcomes, found, left_out


def main(argv: list[str] | None = None) -> int:
    """Run one provider on the postings of a file and print the report."""
    cli = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    cli.add_argument("--path", type=Path, required=True)
    cli.add_argument("--provider", choices=sorted(PROVIDERS), required=True)
    cli.add_argument("--save", type=Path, default=None)
    args = cli.parse_args(argv)
    kind, model, variable = PROVIDERS[args.provider]
    key = os.environ.get(variable, "").strip()
    if not key:
        print(f"{variable} is not set.")
        return 2
    examples = [e for e in postings.load(args.path) if e.status == "labeled"]
    spend = judge.Spend()
    http = httpx.Client(timeout=TIMEOUT)
    chat = CloudChat(
        CloudGate(config.CLOUD_AUDIT_PATH),
        kind(model, key, spend, http),
        "eval",
    )
    outcomes, found, left_out = measure(chat, examples)
    for name, why in left_out.items():
        print(f"left out {name}: {why}")
    if args.save:
        args.save.write_text(json.dumps(found, ensure_ascii=False, indent=1))
    if not outcomes:
        return 1
    print(f"model {model}, {spend.calls} calls, {spend.tokens} tokens")
    print("\n".join(run_extraction.report(outcomes, 1)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
