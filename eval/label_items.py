"""A terminal tool for a person to score the judge's items by hand.

It shows one item at a time (question, reply, statement, quote, CV) and
asks for the scores of the criteria that apply, 0, 1 or 2 each. The scores
are saved after every item, so a session can stop and go on later.

What it does not do: it never reads the designed scores of the items
(`judge_items_design.jsonl`) or any score of the judge, so the person scores
before seeing either (`eval/judge_rubric.md`, "How a judge is accepted"),
and it sends nothing anywhere.

It asks only for the items in `config.EVAL_HUMAN_ITEMS`. Run
`task eval-label`; the scores go to `eval/results/judge_human_labels.json`.
"""

import json
import sys
from collections.abc import Callable
from pathlib import Path

import config
from eval import judge

# A person's scores are kept apart from the model's (`judge_labels.json`),
# so the two sets can be compared.
HUMAN_LABELS_PATH = judge.RESULTS_DIR / "judge_human_labels.json"

TEXT = (
    "Scores: 0, 1 or 2 for each criterion, in the order shown, separated by "
    "spaces. b = score the last item again, q = stop and save."
)
HELP = {
    "support": "support  (does the quote support the claim?)",
    "faithfulness": "faithfulness  (anything not in the CV?)",
    "answer": "answer  (does it reply to the question?)",
}


def read_scores(text: str, scored: list[str]) -> dict[str, int] | None:
    """Read a line of scores, or None when it is not one for this item."""
    parts = text.split()
    if len(parts) != len(scored) or any(
        p not in ("0", "1", "2") for p in parts
    ):
        return None
    return {c: int(p) for c, p in zip(scored, parts, strict=True)}


def save(labels: dict[str, dict[str, int]], path: Path) -> None:
    """Write the scores to a file, replacing it only when complete."""
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(".tmp")
    temporary.write_text(
        json.dumps({"labels": labels}, indent=1, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    temporary.replace(path)


def load(path: Path) -> dict[str, dict[str, int]]:
    """Read the scores given so far; none when there is no file."""
    return judge.read_labels(path) if path.exists() else {}


def show(item: dict, done: int, total: int) -> str:
    """Write one item as the person reads it."""
    criteria = "\n".join(f"  {HELP[c]}" for c in item["scored"])
    return (
        f"\n=== {item['id']}  ({done + 1} of {total}) ===\n"
        f"CV:\n{item['cv']}\n"
        f"Question: {item['question']}\n"
        f"Reply:    {item['reply']}\n"
        f"Statement: {item['statement']}\n"
        f"Quote:    {item['evidence'] or '(none)'}\n\n"
        f"Score, in this order:\n{criteria}"
    )


def run(
    items: list[dict],
    path: Path,
    ask: Callable[[str], str] = input,
    say: Callable[[str], None] = print,
) -> bool:
    """Ask for the scores of every item not scored yet.

    Returns:
        True when every item has its scores, False when the person stopped.
    """
    labels = load(path)
    say(TEXT)
    index = 0
    while index < len(items):
        item = items[index]
        if item["id"] in labels:
            index += 1
            continue
        say(show(item, index, len(items)))
        answer = ask("> ").strip().lower()
        if answer == "q":
            save(labels, path)
            return False
        if answer == "b":
            index = back(items, labels, index)
            continue
        scores = read_scores(answer, item["scored"])
        if scores is None:
            say("Not understood: " + TEXT)
            continue
        labels[item["id"]] = scores
        save(labels, path)
        index += 1
    return True


def back(items: list[dict], labels: dict, index: int) -> int:
    """Forget the last given scores and return that item's place."""
    for place in range(index - 1, -1, -1):
        if items[place]["id"] in labels:
            del labels[items[place]["id"]]
            return place
    return index


def main() -> int:
    """Score the items to be labelled, and say how many are done."""
    wanted = set(config.EVAL_HUMAN_ITEMS)
    items = [i for i in judge.read_items() if i["id"] in wanted]
    finished = run(items, HUMAN_LABELS_PATH)
    done = len(load(HUMAN_LABELS_PATH))
    print(f"{done} of {len(items)} items scored")
    return 0 if finished else 1


if __name__ == "__main__":
    sys.exit(main())
