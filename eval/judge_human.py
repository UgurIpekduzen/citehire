"""Agreement of the judge with a person's scores on 20 generated items.

What it does: judges the items in `config.EVAL_HUMAN_ITEMS` with the judge
model (through the cloud gate, `config.EVAL_JUDGE_REPEATS` times each) and
keeps the scores; then measures Cohen's kappa, by criterion with a 95%
interval, between the person and the judge, the person and the model that
scored the first 40 items, and that model and the judge on the same items.

What it does not do: it does not decide who the person is beyond what the
labels file says, and it cannot undo how the scores were made. The person
saw a suggestion from another model for 19 of the 20 items and confirmed or
corrected it (`judge_human_suggestions.json`), which pulls the scores toward
the suggestion; the first item was scored without one. The report counts
the corrections and says this. A judge is accepted by the person's scores
only, so the result also says what the corrections were.

Run `task eval-judge-human -- run` (a cloud call: needs `DATA_MODE=demo`
and `EVAL_GEMINI_API_KEY` in the environment of that one command) and then
`task eval-judge-human -- report` (reads files only).
"""

import argparse
import json
import sys
from datetime import date

import config
from eval import judge, label_items

RESULTS = judge.RESULTS_DIR
VERDICTS_PATH = RESULTS / "judge_human_verdicts.json"
SUGGESTIONS_PATH = RESULTS / "judge_human_suggestions.json"
AGREEMENT_PATH = RESULTS / "judge_human_agreement.json"
NOTE_PATH = RESULTS / "judge_human_agreement.md"
PAIRS = (
    ("person", "judge", "the person and the judge"),
    ("person", "model", "the person and the model's scores"),
    ("model", "judge", "the model's scores and the judge"),
)
CRITERIA = ("support", "faithfulness", "answer")


def run_judge() -> int:
    """Judge the 20 items with the accepted model and keep the scores."""
    key = judge.key_from_environment()
    gate = judge.CloudGate(judge.AUDIT_PATH)
    spend = judge.Spend()
    client = judge.GeminiClient(config.EVAL_JUDGE_MODEL, key, spend)
    wanted = set(config.EVAL_HUMAN_ITEMS)
    items = [i for i in judge.read_items() if i["id"] in wanted]
    verdicts = {}
    for number, item in enumerate(items, 1):
        verdict = judge.Judge(client, gate).judge(item)
        verdicts[item["id"]] = {
            "scores": verdict.scores,
            "agreement": verdict.agreement,
            "runs": verdict.runs,
        }
        print(f"  {number}/{len(items)}", end="\r", flush=True)
    record = {
        "model": config.EVAL_JUDGE_MODEL,
        "date": date.today().isoformat(),
        "repeats": config.EVAL_JUDGE_REPEATS,
        "tokens": spend.tokens,
        "calls": spend.calls,
        "verdicts": verdicts,
    }
    VERDICTS_PATH.write_text(
        json.dumps(record, indent=1) + "\n", encoding="utf-8"
    )
    print(f"{len(verdicts)} items, {spend.calls} calls, {spend.tokens} tokens")
    return 0


def score_sets() -> dict[str, dict[str, dict[str, int]]]:
    """Read the three sets of scores: person, model labels and judge."""
    verdicts = json.loads(VERDICTS_PATH.read_text(encoding="utf-8"))
    return {
        "person": label_items.load(label_items.HUMAN_LABELS_PATH),
        "model": judge.read_labels(judge.LABELS_PATH),
        "judge": {k: v["scores"] for k, v in verdicts["verdicts"].items()},
    }


def kappa_rows(
    first: dict[str, dict[str, int]], second: dict[str, dict[str, int]]
) -> dict[str, dict]:
    """Measure kappa by criterion on the items both sets have scored."""
    rows = {}
    for criterion in CRITERIA:
        ids = sorted(
            i
            for i in first
            if criterion in first[i] and criterion in second.get(i, {})
        )
        if not ids:
            continue
        a = [first[i][criterion] for i in ids]
        b = [second[i][criterion] for i in ids]
        low, high = judge.kappa_interval(a, b)
        rows[criterion] = {
            "kappa": round(judge.cohen_kappa(a, b), 3),
            "low": round(low, 3),
            "high": round(high, 3),
            "n": len(ids),
            "exact": sum(x == y for x, y in zip(a, b, strict=True)),
        }
    return rows


def corrections(person: dict[str, dict[str, int]]) -> dict:
    """Count the items where the person changed the suggestion."""
    text = SUGGESTIONS_PATH.read_text(encoding="utf-8")
    suggestions = json.loads(text)["suggestions"]
    changed = sorted(i for i in suggestions if person.get(i) != suggestions[i])
    return {
        "suggested": len(suggestions),
        "changed": changed,
        "without_suggestion": sorted(set(person) - set(suggestions)),
    }


def disagreements(
    person: dict[str, dict[str, int]], judged: dict[str, dict[str, int]]
) -> list[dict]:
    """List the items and criteria where the person and the judge differ."""
    rows = []
    for item in sorted(person):
        for criterion, value in person[item].items():
            other = judged.get(item, {}).get(criterion)
            if other is not None and other != value:
                rows.append(
                    {
                        "item": item,
                        "criterion": criterion,
                        "person": value,
                        "judge": other,
                    }
                )
    return rows


def build() -> dict:
    """Build the whole agreement record from the saved files."""
    sets = score_sets()
    pairs = {}
    for first, second, _ in PAIRS:
        pairs[f"{first}_{second}"] = kappa_rows(sets[first], sets[second])
    person_judge = pairs["person_judge"]
    reached = bool(person_judge) and all(
        r["kappa"] >= config.EVAL_JUDGE_MIN_KAPPA
        for r in person_judge.values()
    )
    return {
        "date": date.today().isoformat(),
        "judge": config.EVAL_JUDGE_MODEL,
        "items": len(sets["person"]),
        "method": "model suggestion, human-corrected",
        "min_kappa": config.EVAL_JUDGE_MIN_KAPPA,
        "kappa": pairs,
        "judge_reached_minimum_with_person": reached,
        "corrections": corrections(sets["person"]),
        "disagreements": disagreements(sets["person"], sets["judge"]),
    }


def table(record: dict) -> list[str]:
    """Write the kappa rows of the three pairs as a Markdown table."""
    lines = [
        "| Pair | Criterion | n | Same score | Kappa [95% interval] |",
        "|---|---|---|---|---|",
    ]
    for first, second, name in PAIRS:
        rows = record["kappa"][f"{first}_{second}"]
        for criterion, r in rows.items():
            lines.append(
                f"| {name} | {criterion} | {r['n']} | {r['exact']} | "
                f"{r['kappa']:.2f} [{r['low']:.2f}, {r['high']:.2f}] |"
            )
    return lines


def note(record: dict) -> str:
    """Write the short note that goes with the agreement file."""
    fixed = record["corrections"]
    verdict = (
        "The judge reached the minimum kappa on all three criteria with "
        "the person's scores."
        if record["judge_reached_minimum_with_person"]
        else "The judge did not reach the minimum kappa on every criterion "
        "with the person's scores."
    )
    below = [
        c
        for c, r in record["kappa"]["person_judge"].items()
        if r["low"] < record["min_kappa"]
    ]
    if below:
        verdict += (
            " The lower end of the interval is below the minimum for "
            f"{', '.join(below)}: with 20 items the estimate reaches the "
            "minimum but the data do not rule out a lower kappa."
        )
    lines = [
        "# Judge agreement with a person",
        "",
        f"The judge (`{record['judge']}`) scored {record['items']} "
        "generated items "
        f"{config.EVAL_JUDGE_REPEATS} times each; a person scored the same "
        f"items by hand. Minimum kappa {record['min_kappa']}. {verdict}",
        "",
        f"Method: {record['method']}. The judge is accepted as checked by "
        "a person, with the limits below.",
        "",
        *table(record),
        "",
        "## How the person's scores were made",
        "",
        "The person scored the first item alone. For the other "
        f"{fixed['suggested']} items another model's suggestion was shown "
        "and the person confirmed it or gave a score of their own: "
        f"{len(fixed['changed'])} of {fixed['suggested']} were changed "
        f"({', '.join(fixed['changed'])}). This is a person who checked a "
        "model's scores, not one who scored from nothing; seeing a "
        "suggestion pulls the scores toward it, so the agreement of the "
        "person with that kind of model may read higher than a blind "
        "scoring would give.",
        "",
        "## Where the person and the judge differ",
        "",
        "| Item | Criterion | Person | Judge |",
        "|---|---|---|---|",
        *[
            f"| {d['item']} | {d['criterion']} | {d['person']} | "
            f"{d['judge']} |"
            for d in record["disagreements"]
        ],
        "",
        "## Limits",
        "",
        "- Twenty items, one person: the intervals are wide.",
        "- The items are generated, each with a known flaw or none, so "
        "every score occurs more often than in real answers.",
        "- The suggestion came from a model of the same provider as the "
        "judge.",
        "- A criterion with few items (those scored on `answer` only) has "
        "a very wide interval.",
        "",
    ]
    return "\n".join(lines)


def make_report() -> int:
    """Write the agreement file and the note from the saved scores."""
    record = build()
    AGREEMENT_PATH.write_text(
        json.dumps(record, indent=1) + "\n", encoding="utf-8"
    )
    text = note(record)
    NOTE_PATH.write_text(text, encoding="utf-8")
    print(text)
    return 0


def main(argv: list[str] | None = None) -> int:
    """Run the judge (`run`) or write the report (`report`)."""
    cli = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    cli.add_argument("command", choices=("run", "report"))
    args = cli.parse_args(argv)
    return run_judge() if args.command == "run" else make_report()


if __name__ == "__main__":
    sys.exit(main())
