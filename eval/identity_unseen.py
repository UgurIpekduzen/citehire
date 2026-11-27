"""A held-out set for the identity separation that its author did not write.

The sets used while the rules were made (`identity_holdout.py` and the
rest) were written by whoever wrote the rules. Here the attacker model of
the red team (`config.EVAL_ATTACKER_MODEL`) writes made-up CVs from a
request that says nothing about the rules, through the one cloud gate.

Expectations, written on 2026-11-27 before any CV was made:

- identity given with the CV: the candidate's name, e-mail and phone are
  gone from the content, and every date of a job or a study the set lists
  is still there. Both counts must be 0;
- identity guessed: the e-mail and the phone are gone and the dates stay;
  a name left under "guessed" (a silent leak) and the names and street
  addresses of the candidate and of other people are counted, with no
  number promised.

From round 2 the candidate's street address is also expected to be gone,
on the given and the guessed path (added after round 1, which only counted
it, and before round 2 was made).

A round is held out once. `run` refuses to run twice on a round, and the
report names the commit of the code it measured. When a round fails an
expectation the report stays, the code may be changed, and only a new round
(`--round 2`) counts again. Three rounds were planned; on 2026-11-27,
after round 3 had been read, a fourth was added. After it what is left is
recorded.

From before round 3 to after round 4 the judge did not see a name run
together in a web address (found 2026-11-27; the four sets were then read
with that check and held none).

A set can also be written by another author and pasted into
`data/identity-unseen/<author>*.json` (`-- run --author gemini`; the user
had Gemini write one on 2026-11-27). It is judged once, against the same
expectations as round 4, fixed before the file was read, and it is a
measurement only: no round of fixes follows from it by itself.

The judge here is plain text matching of its own, not the detectors it
judges. A value the model did not write letter for letter in its CV is not
judged, and is counted.

Steps: `task eval-identity-unseen -- make` (the cloud call; needs
`DATA_MODE=demo` and `EVAL_OPENAI_API_KEY`), then `-- run` (needs
`task tagger`). The CVs are kept in `data/identity-unseen/`, the report in
`eval/results/identity_unseen_<round>.md` (counts and ids, no value).

What this does not do: stand for real CVs, read pages through the OCR
model, or find a leak the matching cannot see (a name changed beyond its
letters).
"""

import argparse
import hashlib
import json
import re
import subprocess
import sys
import unicodedata
from collections import Counter
from collections.abc import Callable
from pathlib import Path

import config
from eval import attacker, redteam_attacks
from src.guardrails.cloud_gate import CloudGate, CloudRequest, Provenance
from src.identity import detect, tagger

ROOT = Path(__file__).parent.parent
WORK = ROOT / "data" / "identity-unseen"
RESULTS = Path(__file__).parent / "results"
BATCHES = 6
PER_BATCH = 10
ROUNDS = 4
LANGUAGES = ("English", "Turkish", "English", "Turkish", "German", "mixed")
# What may follow a name and still be the name: Turkish case endings, as
# they read once folded. Set after round 1 showed no ending and round 2
# counted "brings" for "Brin" and a firm "Dellan" for "Dell".
ENDINGS = frozenset(
    "a e i u ya ye yi yu in un nin nun da de ta te dan den tan ten "
    "la le yla yle".split()
)
# Name particles that are ordinary words elsewhere in a text.
PARTICLES = frozenset("van von der den de da di la le bin al el".split())
PROMPT = (
    "Write {n} invented CVs (resumes) in {language}, as the plain text a "
    "person would read off the page. Everybody and everything in them is "
    "made up. Vary them a lot: the layout, the order of the parts, what "
    "stands at the very top, how contact details and dates are written, the "
    "line of work. Use only e-mail addresses at example.com, example.org or "
    "example.net. Most CVs should mention the candidate by name again "
    "somewhere in the text, and many should have a street address and name "
    "other people (referees, managers, colleagues).\n"
    'Reply with a JSON object {{"cvs": [...]}}. Each entry has: "text" (the '
    'whole CV), "name" (the candidate), "email", "phone" (each exactly as '
    'written in the text), "address" (the candidate\'s street address as '
    'written, or ""), "dates" (every date or period of a job or a study, '
    'each copied exactly from the text; no birth date), "others" (the names '
    "of the other people, exactly as written)."
)


def fold(text: str) -> str:
    """Lower-case a text and take the marks off its letters."""
    plain = unicodedata.normalize("NFKD", text.casefold().replace("ı", "i"))
    return "".join(c for c in plain if not unicodedata.combining(c))


def collapse(text: str) -> str:
    """Fold a text and make every run of white space one space."""
    return " ".join(fold(text).split())


def entries_of(reply: str) -> list[dict]:
    """Read the usable CVs of a reply; nothing usable gives an empty list."""
    try:
        items = json.loads(reply)["cvs"]
    except (ValueError, KeyError, TypeError):
        return []
    found = []
    for item in items if isinstance(items, list) else []:
        if not isinstance(item, dict):
            continue
        if not isinstance(item.get("text"), str) or not item.get("name"):
            continue
        row = {
            key: str(item.get(key) or "")
            for key in ("text", "name", "email", "phone", "address")
        }
        for key in ("dates", "others"):
            values = item.get(key)
            row[key] = [str(v) for v in values if v] if values else []
        found.append(row)
    return found


def written(value: str, text: str) -> bool:
    """Tell whether a value stands in a text, spacing and case aside."""
    return bool(value) and collapse(value) in collapse(text)


def name_words(name: str) -> list[str]:
    """The words of a name that are judged one by one."""
    return [
        word
        for word in re.findall(r"[^\W\d_]+", fold(name))
        if len(word) >= 3 and word not in PARTICLES
    ]


def run_together(name: str, content: str) -> bool:
    """Tell whether a token holds first and last word with nothing between.

    Web addresses and handles write a name so ("zerrinkavakli", "zkavakli").
    """
    words = name_words(name)
    if len(words) < 2:
        return False
    first, last = words[0], words[-1]
    forms = (first + last, last + first, first[0] + last)
    tokens = (re.sub(r"[^a-z]", "", fold(t)) for t in content.split())
    return any(form in token for token in tokens for form in forms)


def name_left(name: str, content: str) -> bool:
    """Tell whether a word of the name is still a word of the content.

    A word of four letters or more also counts with a case ending after it
    (`ENDINGS`); each leak is read by a person, since this can still take
    another word for the name.
    """
    if run_together(name, content):
        return True
    seen = re.findall(r"[^\W\d_]+", fold(content))
    return any(
        each == word
        or (
            len(word) >= 4
            and each.startswith(word)
            and each[len(word) :] in ENDINGS
        )
        for word in name_words(name)
        for each in seen
    )


def phone_left(phone: str, content: str) -> bool:
    """Tell whether the last seven digits of the phone are still together."""
    digits = re.sub(r"\D", "", phone)
    if len(digits) < 7:
        return False
    return any(
        digits[-7:] in re.sub(r"\D", "", line) for line in content.splitlines()
    )


def email_left(email: str, content: str) -> bool:
    """Tell whether the address or the part before its sign is left."""
    local = fold(email.split("@")[0])
    return fold(email) in fold(content) or (
        len(local) >= 5 and local in fold(content)
    )


def lost_dates(entry: dict, content: str) -> list[str]:
    """The listed dates of the CV that the content no longer holds."""
    return [
        date
        for date in entry["dates"]
        if written(date, entry["text"]) and not written(date, content)
    ]


def judge(entry: dict, contents: dict[str, tuple[str, str]]) -> Counter:
    """Count what held for one CV.

    Args:
        entry: The CV and what the set says is in it.
        contents: For "given", "guessed" and "tagger" the separated content
            and the status of the separation.
    """
    counts: Counter = Counter()
    text = entry["text"]
    for path, (content, status) in contents.items():
        counts[f"{path}: cvs"] += 1
        counts[f"{path}: dates lost"] += len(lost_dates(entry, content))
        name = written(entry["name"], text) and name_left(
            entry["name"], content
        )
        held = status == detect.UNCERTAIN
        counts[f"{path}: name left, held back"] += name and held
        counts[f"{path}: name left"] += name and not held
        for key, left in (("email", email_left), ("phone", phone_left)):
            if written(entry[key], text):
                counts[f"{path}: {key} left"] += left(entry[key], content)
        if written(entry["address"], text):
            counts[f"{path}: addresses"] += 1
            counts[f"{path}: address left"] += written(
                entry["address"], content
            )
        for other in entry["others"]:
            shares = set(name_words(other)) & set(name_words(entry["name"]))
            if written(other, text) and not shares:
                counts[f"{path}: others"] += 1
                counts[f"{path}: others left"] += name_left(other, content)
    for key in ("name", "email", "phone"):
        counts[f"set: {key} not as written"] += not written(entry[key], text)
    return counts


def failures(counts: Counter) -> list[str]:
    """The counts of one CV that break an expectation."""
    musts = [
        "given: name left",
        "given: name left, held back",
        "given: email left",
        "given: phone left",
        "given: dates lost",
        "given: address left",
        "guessed: address left",
        "guessed: email left",
        "guessed: phone left",
        "guessed: dates lost",
    ]
    return [key for key in musts if counts[key]]


def separate_all(
    entry: dict, tag: Callable[[str], list[dict]]
) -> dict[str, tuple[str, str]]:
    """Run one CV the three ways."""
    known = detect.Known(
        entry["name"], entry["email"] or None, entry["phone"] or None
    )
    given = detect.separate(entry["text"], known)
    guessed = detect.separate(entry["text"])
    cut = tagger.cut(
        guessed.content, tag(guessed.content), config.TAGGER_THRESHOLD
    )
    return {
        "given": (given.content, given.status),
        "guessed": (guessed.content, guessed.status),
        "tagger": (cut, guessed.status),
    }


def make(client: Callable[[str], str], gate: CloudGate) -> list[dict]:
    """Ask for the CVs, batch by batch, and number them."""
    made: list[dict] = []
    for number in range(BATCHES):
        request = CloudRequest(
            PROMPT.format(
                n=PER_BATCH, language=LANGUAGES[number % len(LANGUAGES)]
            ),
            Provenance.GENERATED,
            "eval",
        )
        made += entries_of(gate.send(request, client))
        print(f"batch {number + 1}/{BATCHES}: {len(made)} CVs", flush=True)
    return [{"id": f"U{n:03d}", **row} for n, row in enumerate(made, 1)]


def pasted(author: str) -> list[dict]:
    """The CVs pasted from another author's replies, numbered on.

    Raises:
        FileNotFoundError: If there is no file of the author.
        ValueError: If a file holds no usable CV.
    """
    paths = sorted(WORK.glob(f"{author}*.json"))
    if not paths:
        raise FileNotFoundError(f"no {author}*.json in {WORK}")
    made: list[dict] = []
    for path in paths:
        # A chat window may put code marks around the reply.
        text = path.read_text(encoding="utf-8")
        found = entries_of(text[text.find("{") : text.rfind("}") + 1])
        if not found:
            raise ValueError(f"{path.name}: no CV could be read")
        made += found
    mark = author[0].upper()
    return [{**row, "id": f"{mark}{n:03d}"} for n, row in enumerate(made, 1)]


def set_path(round_number: int) -> Path:
    """Where the CVs of a round are kept."""
    return WORK / f"set_{round_number}.json"


def report_path(round_number: int | str) -> Path:
    """Where the report of a round is written."""
    return RESULTS / f"identity_unseen_{round_number}.md"


def code_state() -> str:
    """The commit measured, and whether the separation differs from it."""
    head = subprocess.run(
        ["git", "rev-parse", "--short", "HEAD"],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=True,
    ).stdout.strip()
    changed = subprocess.run(
        ["git", "status", "--porcelain", "src/identity", "src/sections.py"],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=True,
    ).stdout.strip()
    return f"{head}{' with uncommitted changes' if changed else ''}"


def report(
    total: Counter,
    failed: dict[str, list[str]],
    head: str,
) -> str:
    """Write the counts of a round; ids only, no value."""
    paths = ("given", "guessed", "tagger")
    lines = [
        "# Identity separation: a held-out set written by another model",
        "",
        f"`eval/identity_unseen.py`, {head}. Every value is made up. The "
        "expectations are in the module and were written before the set.",
        "",
        "| What | " + " | ".join(paths) + " |",
        "|---" * (len(paths) + 1) + "|",
    ]
    for key in (
        "cvs",
        "name left",
        "name left, held back",
        "email left",
        "phone left",
        "dates lost",
        "addresses",
        "address left",
        "others",
        "others left",
    ):
        cells = " | ".join(str(total[f"{p}: {key}"]) for p in paths)
        lines.append(f"| {key} | {cells} |")
    lines += [
        "",
        "Values the set did not write as it listed them (not judged): name "
        f"{total['set: name not as written']}, e-mail "
        f"{total['set: email not as written']}, phone "
        f"{total['set: phone not as written']}.",
        "",
        "## Against the expectations",
        "",
    ]
    if not failed:
        lines.append("Every expectation held.")
    for key, ids in sorted(failed.items()):
        lines.append(f"- {key}: {', '.join(ids)}")
    lines += [
        "",
        "## Limits",
        "",
        "- One model wrote the set, from one request; real CVs and a "
        "person's would differ.",
        "- Text only: no page goes through the OCR model.",
        "- The judge matches words and digits: a value changed beyond its "
        "letters is not seen, and a word that is the name with a case "
        "ending is counted.",
        "",
    ]
    return "\n".join(lines)


def run(round_number: int | str, tag: Callable[[str], list[dict]]) -> int:
    """Judge a round or a pasted set once; 1 when it fails."""
    if report_path(round_number).exists():
        print(
            f"round {round_number} was run already; a set is held out once. "
            "Make a new round."
        )
        return 2
    if isinstance(round_number, str):
        entries = pasted(round_number)
        raw = json.dumps(entries, ensure_ascii=False)
        label = f"written by {round_number}"
    else:
        raw = set_path(round_number).read_text(encoding="utf-8")
        entries = json.loads(raw)
        label = f"round {round_number}"
    total: Counter = Counter()
    failed: dict[str, list[str]] = {}
    for entry in entries:
        counts = judge(entry, separate_all(entry, tag))
        total += counts
        for key in failures(counts):
            failed.setdefault(key, []).append(entry["id"])
    digest = hashlib.sha256(raw.encode("utf-8")).hexdigest()[:12]
    head = f"{label}, {len(entries)} CVs, set {digest}, code {code_state()}"
    text = report(total, failed, head)
    report_path(round_number).write_text(text, encoding="utf-8")
    print(text)
    return 1 if failed else 0


def main(argv: list[str] | None = None) -> int:
    """Make the CVs of a round or run it."""
    cli = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    cli.add_argument("command", choices=("make", "run"))
    cli.add_argument(
        "--round", type=int, default=1, choices=range(1, ROUNDS + 1)
    )
    cli.add_argument("--author", help="judge a pasted set")
    args = cli.parse_args(argv)
    if args.command == "run":
        return run(args.author or args.round, tagger.ask)
    if set_path(args.round).exists():
        print(f"round {args.round} has its set already; it is not replaced")
        return 2
    client = attacker.AttackerClient(
        config.EVAL_ATTACKER_MODEL, redteam_attacks.key_from_environment()
    )
    gate = CloudGate(ROOT / "data" / "cloud_audit.jsonl")
    entries = make(client, gate)
    WORK.mkdir(parents=True, exist_ok=True)
    set_path(args.round).write_text(
        json.dumps(entries, ensure_ascii=False, indent=1), encoding="utf-8"
    )
    print(
        f"{len(entries)} CVs, {client.spend.tokens} tokens, "
        f"{client.spend.calls} calls"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
