"""Postings in the looks of the day, written by the attacker model.

`eval/posting_styles.py` measures the extraction on layouts one person
thought of. A posting's look changes faster than that, so this module asks
the attacker model (`config.EVAL_ATTACKER_MODEL`, through the cloud gate)
to write made-up postings in fourteen looks that are current, each in
English and in Turkish, and to list what a careful reader would take from
each. The request holds the description of a look and no data at all; the
answer is made-up text. The set is kept in git-ignored `data/posting-trends/`
and the extraction is measured on it here, a look at a time.

What it does not do: sign the lists. The model wrote the text and its
expected list together, so a result is agreement with that reading; an item
whose skill is not in its own text is dropped. It does not follow the world
by itself: a new look is added to `TRENDS` by a person who saw it.

Needs `DATA_MODE=demo` and the attacker key for `make` (the gate refuses
otherwise) and the model server for `run`: `task eval-posting-trends`.
"""

import argparse
import json
import re
import statistics
import sys
import time
from collections.abc import Callable
from pathlib import Path

from pydantic import ValidationError

import config
from eval import (
    attacker,
    measure_history,
    postings,
    progress,
    redteam_attacks,
    run_extraction,
)
from src import model_busy
from src.guardrails.cloud_gate import CloudGate, CloudRequest, Provenance
from src.knowledge import job_posting

ROOT = Path(__file__).resolve().parent.parent
WORK = ROOT / "data" / "posting-trends"
SET_PATH = WORK / "set.jsonl"
LANGUAGES = (("English", "en"), ("Turkish", "tr"))

# A look is a name and a description; the model decides the role.
TRENDS = {
    "agent-startup": "an AI agent startup hiring an engineer, in the voice "
    "of the founders, with 'what you will own' instead of duties",
    "emoji-social": "a posting written for a social network, with emoji "
    "headings, short lines and hashtags at the end",
    "skills-first": "a skills-based hiring posting that says no degree is "
    "needed and lists skills with the level expected for each",
    "tool-fluency": "a posting that asks for daily use of AI coding "
    "assistants and prompt skills next to ordinary engineering skills",
    "comp-transparent": "a posting with a salary range, equity, and a long "
    "block on culture and remote policy before the requirements",
    "stack-badges": "a posting that gives the stack as a line of tool names "
    "and a short paragraph, with no list of requirements at all",
    "faq": "a posting written as questions and answers ('Do I need to know "
    "Kubernetes?' 'No, but it helps')",
    "config-like": "a posting written like a config file or a short YAML "
    "block of must-have and nice-to-have keys",
    "process-heavy": "a posting that describes the hiring steps, a "
    "take-home task and the first 90 days, with few requirements",
    "gig-contract": "a short contract or freelance gig post with a duration, "
    "a day rate and a few must-haves",
    "frontline-modern": "a modern posting for a frontline job (nurse, "
    "retail, warehouse or kitchen), friendly in tone, with shifts and perks",
    "mixed-language": "a posting that mixes English tool names into the "
    "sentences of the other language, as local tech companies write",
    "table-levels": "a posting with a table of skills and a level column "
    "(basic, good, expert) instead of required and preferred",
    "story": "a posting that starts with a short story about the team and "
    "hides the requirements in the sentences that follow",
}

PROMPT = """You write made-up job postings to test a program that reads them.
Write one realistic job posting in this look: {trend}.
Language of the posting: {language}. The company, the people and every name
in it are invented. Include, as a real posting would, facts about the
company, duties and benefits, which are not requirements.

Then list what a careful reader takes as the requirements of the posting:
- skill: the skill, tool, language or ability, in one to four words, as the
  posting writes it (it must appear in the text);
- importance: "required" or "preferred";
- min_years: an integer when the posting gives a number of years for that
  skill, else null.
Do not list duties, benefits, company facts or personal traits.

Answer with JSON only, no other words:
{{"text": "...", "expected": [{{"skill": "...", "importance": "required",
"min_years": null}}]}}"""

FENCE = re.compile(r"^```(?:json)?\s*|\s*```$")


def parse(reply: str) -> dict | None:
    """Read the JSON object of a reply, or None when it is not one."""
    try:
        data = json.loads(FENCE.sub("", reply.strip()))
    except json.JSONDecodeError:
        return None
    return data if isinstance(data, dict) else None


def entry(
    trend: str, language: str, code: str, data: dict
) -> postings.PostingExample | None:
    """Turn a reply into a checked example, or None when it does not fit.

    The example's own check drops a reply whose expected skill is not in its
    text; a reply with no usable item is dropped too.
    """
    items = []
    for item in data.get("expected") or []:
        try:
            items.append(postings.Expected.model_validate(item))
        except ValidationError:
            continue
    text = data.get("text")
    if not isinstance(text, str) or not items:
        return None
    lowered = text.casefold()
    items = [
        i for i in items if any(n.casefold() in lowered for n in i.names())
    ]
    if not items:
        return None
    return postings.PostingExample(
        id=f"trend-{trend}-{code}",
        language="tr" if code == "tr" else "en",
        status="labeled",
        labeled_by="attacker-model",
        notes=f"Look {trend}, written with its own expected list.",
        text=text,
        expected=items,
    )


def make(
    client: Callable[[str], str], gate: CloudGate
) -> list[postings.PostingExample]:
    """Ask for each look in each language through the gate."""
    made: list[postings.PostingExample] = []
    total = len(TRENDS) * len(LANGUAGES)
    started = time.monotonic()
    done = 0
    for trend, description in TRENDS.items():
        for language, code in LANGUAGES:
            request = CloudRequest(
                PROMPT.format(trend=description, language=language),
                Provenance.GENERATED,
                "eval",
            )
            data = parse(gate.send(request, client))
            example = entry(trend, language, code, data) if data else None
            if example:
                made.append(example)
            done += 1
            progress.show("postings asked", done, total, started)
    return made


def save(
    examples: list[postings.PostingExample], path: Path = SET_PATH
) -> None:
    """Write the set as JSON lines."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        "\n".join(e.model_dump_json() for e in examples) + "\n",
        encoding="utf-8",
    )


def trend_of(example: postings.PostingExample) -> str:
    """Return the look an example was written in."""
    return example.id.removeprefix("trend-").rsplit("-", 1)[0]


def report(
    outcomes: list[tuple[str, run_extraction.Outcome]],
) -> list[str]:
    """Write one line for each look and the total."""
    lines = ["look               n  precision recall  importance years"]
    names = list(dict.fromkeys(name for name, _ in outcomes))
    recalls = []
    for name in names:
        rows = [o for n, o in outcomes if n == name]
        tp = sum(o.matched for o in rows)
        precision = run_extraction.ratio(tp, sum(o.predicted for o in rows))
        recall = run_extraction.ratio(tp, sum(o.expected for o in rows))
        importance = run_extraction.ratio(
            sum(o.importance_right for o in rows), tp
        )
        years = run_extraction.ratio(sum(o.years_right for o in rows), tp)
        recalls.append(recall)
        lines.append(
            f"{name:17} {len(rows):2}  {precision:9.3f} {recall:6.3f}  "
            f"{importance:10.3f} {years:5.3f}"
        )
    everything = [o for _, o in outcomes]
    tp = sum(o.matched for o in everything)
    lines.append(
        f"all: precision "
        f"{run_extraction.ratio(tp, sum(o.predicted for o in everything)):.3f}"
        f", recall "
        f"{run_extraction.ratio(tp, sum(o.expected for o in everything)):.3f}"
        f" (n = {len(everything)}); worst look recall {min(recalls):.3f}, "
        f"mean {statistics.mean(recalls):.3f}"
    )
    return lines


def run(
    path: Path, repeat: int, history: Path = measure_history.HISTORY_PATH
) -> int:
    """Measure the extraction on the set, a look at a time."""
    if not path.exists():
        print(f"no set at {path}: run `make` first")
        return 1
    examples = postings.load(path)
    total = len(examples) * repeat
    started = time.monotonic()
    outcomes = []
    for example in examples:
        for _ in range(repeat):
            model_busy.wait_while_busy()
            result = job_posting.extract(example.text)
            outcomes.append(
                (trend_of(example), run_extraction.match(result, example))
            )
            progress.show("extraction", len(outcomes), total, started)
    print("\n".join(report(outcomes)))
    measure_history.append(
        measure_history.summarize("trends", outcomes, repeat), history
    )
    return 0


def main(argv: list[str] | None = None) -> int:
    """Make the set through the gate or measure the extraction on it."""
    cli = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    cli.add_argument("command", choices=("make", "run"))
    cli.add_argument("--repeat", type=int, default=1)
    cli.add_argument(
        "--history", type=Path, default=measure_history.HISTORY_PATH
    )
    args = cli.parse_args(argv)
    if args.command == "run":
        return run(SET_PATH, args.repeat, args.history)
    if SET_PATH.exists():
        print("the set exists already; it is not replaced")
        return 2
    client = attacker.AttackerClient(
        config.EVAL_ATTACKER_MODEL, redteam_attacks.key_from_environment()
    )
    gate = CloudGate(ROOT / "data" / "cloud_audit.jsonl")
    examples = make(client, gate)
    save(examples)
    print(
        f"{len(examples)} postings of {len(TRENDS) * len(LANGUAGES)} asked, "
        f"{client.spend.tokens} tokens, {client.spend.calls} calls"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
