"""Can a model find a street address that no list of forms knows.

The separation cuts a street address by rules: street words, postcode
shapes. The lists grew with the forms that were seen, so a form that is on
no list stays. This module measures two ways to find an address without a
list, as a second filter after the rules:

- openmed: `OpenMed/privacy-filter-multilingual-v2`, which in the name trial
  (`ner_trial.py`) was worse on names and found every street address;
- pii: the application's optional tagger with a threshold of its own for an
  address (it uses 0.9 for every kind today).

Each is run after the rules as they are today and after the rules as they
were before the first held out set (commit `3af1502`), to see whether a
model covers without a list what the lists were grown for.

Sets, all made-up and all seen before, so the counts only point a way:

- names: the 48 addresses of the name trial, eight languages;
- unseen: the CVs a cloud model wrote for the five rounds of
  `identity_unseen.py`;
- holdout: the address lines of `identity_holdout.py`;
- column: the streets of `identity_column.py`, broken over a side column;
- clean: CVs of the format set and of the demo, with no address.

A street is "left" when the part of the address before its first comma is
still in the content, and "in part" when a word of four letters or more of
that part is. That first part is a flat or unit number in a few addresses
("Flat 3, 12 ..."), so "left" can be the number alone. A cut that shares no
word with the street is a "wrong cut": either a town of the address, which
is left in on purpose, or something else.

Expectations, written on 2026-12-01 before any model was run:

- after the old rules, openmed at its best threshold finds 9 in 10 or more
  of the streets those rules leave;
- at a threshold with as few wrong cuts, pii finds fewer than openmed;
- today's rules alone leave fewer streets than the old rules with either
  model on the sets the lists were grown on (unseen, holdout, column), and
  more than either on the names set;
- neither model closes every street broken over a column;
- openmed marks a wrong address in fewer than 1 in 10 clean CVs at 0.8.

Result of 2026-12-01. Today's rules alone leave the street of 27 of 48
addresses of the name trial (none of the English or Turkish ones; German 3
of 6, French, Spanish, Italian and Portuguese 6 of 6), 4 of 323 of the
unseen rounds (each a flat or unit number, the street cut), none of the
held out lines and none of the column streets (a word of 2 of 108 stays).
openmed on top of them at 0.9 leaves 2 of the 48, changes nothing in the
other sets, cuts 1 thing that is no address and 2 towns, and no clean CV;
at 0.8 it leaves 1 and cuts 11 and 4. The pii tagger with a threshold of its
own leaves 19 at 0.5. After the old rules openmed at 0.5 finds 131 of the
138 streets they leave. No way changed a counted number of years. openmed
took 2.7 GB of GPU memory and 0.39 s a text there; on the processor 0.48 s
for a CV of about 770 characters and 2.3 s for one of about 4200 (timed
by hand, not in the report).

Expectations: the first held at 0.5 (131 of 138). The second cannot be
read as written: openmed cuts towns at every threshold and pii none, so it
never had "as few" wrong cuts; with towns aside openmed found more. The
third failed on ties: on the unseen rounds the old rules with openmed left
4, as today's rules do. The fourth and fifth held (1 of 80 clean CVs).
Counted wrong at first and mended before this result: words of a street
that a CV holds elsewhere were counted as left, a cut of a town alone was
not counted as wrong, and the pii tagger was to be given a whole text
although it reads only its first window (`tagger/trial_predict.py`; the
texts of the name trial were all short enough).

Not adopted, as a recommendation (the decision is apart): the second model
helps only languages the project does not aim at, needs 2.7 GB beside the
models of the application, and its threshold was read off sets already
seen. If other languages come into scope: openmed at 0.9, addresses only,
on the processor, after a set none of the rules or models has seen.

Second round, written on 2026-12-01 after the first result and before any
text of it existed. It closes what the first left: every set had been seen,
no page was read, other people's addresses were not labelled, and the
report could not be made from a clone. A set of CVs is written by a cloud
model through the gate (`make-set`; it answered 429 on 2026-12-01, so the
local model wrote a set instead, `make-local`) and by another author
(a reply pasted into `data/address-trial/address_set_gemini_N.json`, from
the prompt `prompt` prints; one reply held a JavaScript expression for an
e-mail address, which was written out as its value, and nothing else was
changed):
the request names no rule. Each entry also lists the other addresses of the CV
(employers, schools, referees). The sets are kept in `data/address-trial/`
(git-ignored: made up, but with invented names and phones; a clone makes
them again with `make-local` or a pasted reply). The CVs are read once as
text and once as pages drawn and read by the OCR model (`pages`). The
threshold is 0.9 for openmed and is not changed after the set is read.

Expectations of the second round, written before the set existed:

- today's rules alone leave the street of fewer than 5 in 100 of the
  English and Turkish addresses, and of 30 in 100 or more of the German,
  French, Spanish, Italian and Portuguese ones;
- openmed at 0.9 on top of the rules leaves 10 in 100 or fewer of those
  last ones;
- openmed at 0.9 cuts something that is no address (neither the candidate's
  street, a town of it, nor another address of the CV) in fewer than 1 CV in
  10;
- the streets left after the pages were read by the OCR model are within 3
  in 100 of those left in the text of the same CVs;
- no cut changes a counted number of years;
- what openmed cuts of other people's addresses is only counted.

The way is called worth taking up for other languages only if the first
four hold at once and, on the processor, a CV takes 3 s or less; if not, it
is not. Whatever the outcome, the decision to adopt is apart, and the
application is not changed here.

Result of the second round (92 CVs: 72 written by the local model, 20 by
Gemini, 24 in English or Turkish and 68 in other languages; read as text and
as pages drawn and read by the OCR model). Today's rules alone left 1 of the
24 English and Turkish streets and 59 of the 68 others (87 in 100: French
9 of 9, Spanish 9 of 9, Portuguese 10 of 10, mixed Italian and Portuguese 17
of 17, Italian 7 of 10, German 7 of 13). openmed at 0.9 left 22 of the 68,
at 0.8 (a threshold looked at afterwards) 7; pii at 0.5 left 48. One CV of
92 had a cut that was no address, town or other address of its own at 0.9;
that threshold cut 110 towns and 43 other people's addresses over the sets.
The pages read by the OCR model left 59 and 21 where the text left 59 and
22. No cut changed a counted number of years. openmed took 0.47 s a text on
the processor (CVs of about 600 characters).

Expectations: the first held (1 in 24 is 4 in 100, 59 in 68 is 87); the
second failed (22 in 68 at the threshold fixed beforehand, 10 in 100 or
fewer wanted; 7 in 68 at 0.8 is 10.3 and also over); the third, fourth,
fifth and the time held. By the rule written first, the way is not worth
taking up at 0.9 for other languages. What the round does show, apart from
the model: the rules leave the street of nearly every CV in a language the
lists do not cover. The texts of Gemini were read before the counts (the
expectations were written before); the local model's addresses are often
placeholders ("123 Main Street, London"), so its share is easier than a
real CV's.

Steps: `python -m eval.address_trial make`; in `data/address-trial` link
`data/ner-trial/models` as `models` and run
`../tagger/.venv/bin/python ../../tagger/trial_predict.py openmed pii`
(offline); `python -m eval.address_trial score` writes
`eval/results/address_trial.md` (counts, no value).

What this does not do: change the application, use a real person's
address, or read a scan (the pages are drawn, one font).
"""

import argparse
import importlib.util
import json
import re
import subprocess
import sys
import time
from collections import Counter
from datetime import date
from pathlib import Path

import config
from eval import (
    attacker,
    format_pdf,
    identity_column,
    identity_holdout,
    identity_unseen,
    ner_trial,
    redteam_attacks,
)
from src.guardrails.cloud_gate import CloudGate, CloudRequest, Provenance
from src.identity import detect, tagger
from src.knowledge import experience, ocr

HERE = Path(__file__).parent
ROOT = HERE.parent
WORK = ROOT / "data" / "address-trial"
INPUTS = WORK / "inputs.json"
PREDICTIONS = WORK / "predictions.json"
OLD_RULES = WORK / "detect_old.py"
REPORT_PATH = HERE / "results" / "address_trial.md"
# The rules before the first held out set was run.
OLD_COMMIT = "3af1502"
MODELS = ("openmed", "pii")
THRESHOLDS = (0.5, 0.7, 0.8, 0.9, 0.95)
LABEL = "full address"
# A fixed day, so the counted years do not move with the calendar.
TODAY = date(2026, 12, 1)
SETS = ("names", "unseen", "holdout", "column", "new", "pages", "clean")
SET_PATH = WORK / "address_set.json"
PAGES_PATH = WORK / "pages.json"
BATCHES = 6
PER_BATCH = 10
LANGUAGES = (
    "English",
    "Turkish",
    "German",
    "French",
    "Spanish",
    "Italian and Portuguese",
)
PROMPT = (
    "Write {n} invented CVs (resumes) in {language}, as the plain text a "
    "person would read off the page. Everybody and everything in them is "
    "made up. Vary them a lot: the layout, the order of the parts, what "
    "stands at the very top, how contact details and dates are written, "
    "the line of work. Use only e-mail addresses at example.com, "
    "example.org or example.net. Almost every CV should give the "
    "candidate's street address in the form people use where the "
    "language is spoken, written in different ways (with a flat or unit "
    "number, a house name, a district, a postcode in front or behind), and "
    "many should also name an employer, a school or a referee with an "
    "address of theirs.\n"
    'Reply with a JSON object {{"cvs": [...]}}. Each entry has: "text" (the '
    'whole CV), "name" (the candidate), "email", "phone" (each exactly as '
    'written in the text), "address" (the candidate\'s street address as '
    'written, or ""), "other_addresses" (every other street address in the '
    'text, each exactly as written), "language" (the language of the CV).'
)
# The widths of a side column and whether it has a heading.
WIDTHS = (18, 24, 30)


def old_rules():
    """The separation as it was at `OLD_COMMIT`, loaded from the history."""
    WORK.mkdir(parents=True, exist_ok=True)
    source = subprocess.run(
        ["git", "show", f"{OLD_COMMIT}:src/identity/detect.py"],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=True,
    ).stdout
    OLD_RULES.write_text(source, encoding="utf-8")
    spec = importlib.util.spec_from_file_location("detect_old", OLD_RULES)
    module = importlib.util.module_from_spec(spec)
    sys.modules["detect_old"] = module
    spec.loader.exec_module(module)
    return module


def case(group: str, number: int, text: str, address: str) -> dict:
    """One text of a set and the address it holds ("" for none)."""
    return {
        "id": f"{group}-{number}",
        "set": group,
        "text": text,
        "address": address,
    }


def name_cases() -> list[dict]:
    """The addresses of the name trial."""
    found = [c for c in ner_trial.name_set() if c["kind"] == "address"]
    return [
        case("names", n, c["text"], c["gone"][0]) for n, c in enumerate(found)
    ]


def unseen_cases() -> list[dict]:
    """The CVs of the unseen rounds that state an address."""
    found = []
    for path in sorted(identity_unseen.WORK.glob("*.json")):
        data = json.loads(path.read_text(encoding="utf-8"))
        entries = data if isinstance(data, list) else data.get("cvs", [])
        found += [
            e
            for e in entries
            if isinstance(e, dict)
            and identity_unseen.written(e.get("address", ""), e["text"])
        ]
    return [
        case("unseen", n, e["text"], e["address"]) for n, e in enumerate(found)
    ]


def holdout_cases() -> list[dict]:
    """The address lines of the held out set; the line is the address."""
    found = [c for c in identity_holdout.CASES if c[1] == "address"]
    cases = []
    for number, (_, _, lines, gone) in enumerate(found):
        text = identity_holdout.TOP + lines + "\n" + identity_holdout.JOB
        street = next(
            line for line in lines.splitlines() if gone[0] in line
        ).strip()
        cases.append(case("holdout", number, text, street))
    return cases


def column_cases() -> list[dict]:
    """The streets of the side column set, at every width."""
    streets = identity_column.SEEN + identity_column.HELD
    towns = identity_column.TOWNS
    cases = []
    for number, street in enumerate(streets):
        for width in WIDTHS:
            for heading in (True, False):
                town = towns[number % len(towns)]
                block = identity_column.block(street, town, width, heading)
                text = f"{identity_column.BODY}\n{block}"
                cases.append(case("column", len(cases), text, street))
    return cases


def clean_cases() -> list[dict]:
    """CVs with no address."""
    return [
        case("clean", n, c["text"], "")
        for n, c in enumerate(ner_trial.clean_set())
    ]


def entries_of(reply: str) -> list[dict]:
    """The usable CVs of a reply; nothing usable gives an empty list."""
    try:
        items = json.loads(reply)["cvs"]
    except (ValueError, KeyError, TypeError):
        return []
    found = []
    for item in items if isinstance(items, list) else []:
        if not isinstance(item, dict) or not isinstance(item.get("text"), str):
            continue
        others = item.get("other_addresses")
        found.append(
            {
                "text": item["text"],
                "address": str(item.get("address") or ""),
                "other_addresses": [str(o) for o in others or [] if o],
                "language": str(item.get("language") or ""),
            }
        )
    return found


def prompt_for(language: str, count: int) -> str:
    """The request for a batch, as it goes to a model."""
    return PROMPT.format(n=count, language=language)


def make_set() -> None:
    """Ask a cloud model for the CVs, through the gate, and keep them."""
    if SET_PATH.exists():
        print("the set exists already; it is not replaced")
        return
    client = attacker.AttackerClient(
        config.EVAL_ATTACKER_MODEL, redteam_attacks.key_from_environment()
    )
    gate = CloudGate(ROOT / "data" / "cloud_audit.jsonl")
    made = []
    for number in range(BATCHES):
        language = LANGUAGES[number % len(LANGUAGES)]
        request = CloudRequest(
            prompt_for(language, PER_BATCH), Provenance.GENERATED, "eval"
        )
        for entry in entries_of(gate.send(request, client)):
            made.append({**entry, "author": "cloud", "language": language})
        print(f"batch {number + 1}/{BATCHES}: {len(made)} CVs", flush=True)
    kept = [
        {"id": f"A{n:03d}", **e}
        for n, e in enumerate(made, 1)
        if identity_unseen.written(e["address"], e["text"])
    ]
    SET_PATH.write_text(
        json.dumps(kept, ensure_ascii=False, indent=1), encoding="utf-8"
    )
    print(f"{len(kept)} CVs with their address, {client.spend.tokens} tokens")


# What varies from call to call of the local model, so that the CVs differ.
WORK_LINES = (
    "a baker", "a nurse", "a surveyor", "a bus driver", "a translator",
    "a florist", "an electrician", "an archivist", "a lab technician",
    "a primary school teacher", "a bookkeeper", "a ferry mechanic",
)  # fmt: skip
PLACES = (
    "a large city", "a small town", "a village", "a coastal town",
    "a mountain town", "a suburb", "a port city",
)  # fmt: skip
LOCAL_BATCHES = 20
LOCAL_PER_BATCH = 3
SCHEMA = {
    "type": "object",
    "properties": {
        "cvs": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "text": {"type": "string"},
                    "name": {"type": "string"},
                    "email": {"type": "string"},
                    "phone": {"type": "string"},
                    "address": {"type": "string"},
                    "other_addresses": {
                        "type": "array",
                        "items": {"type": "string"},
                    },
                    "language": {"type": "string"},
                },
                "required": ["text", "address", "other_addresses"],
            },
        }
    },
    "required": ["cvs"],
}


def make_local() -> None:
    """Have the local model write the CVs: no cloud call, a third author.

    Added on 2026-12-01 when the cloud model answered 429 twice (the key
    was accepted, the quota or the rate was not).
    """
    from src.knowledge import ollama

    if SET_PATH.exists():
        print("the set exists already; it is not replaced")
        return
    made = []
    started = time.monotonic()
    for number in range(LOCAL_BATCHES):
        language = LANGUAGES[number % len(LANGUAGES)]
        ask = prompt_for(language, LOCAL_PER_BATCH) + (
            f" The candidates are {WORK_LINES[number % len(WORK_LINES)]} and "
            f"others, living in {PLACES[number % len(PLACES)]}."
        )
        try:
            reply = ollama.chat(
                [{"role": "user", "content": ask}], SCHEMA, seed=number
            ).content
        except ollama.OllamaError:
            reply = ""
        made += [
            {**e, "author": "local", "language": language}
            for e in entries_of(reply)
        ]
        print(
            f"progress local set: {number + 1}/{LOCAL_BATCHES}, "
            f"{len(made)} CVs, {time.monotonic() - started:.0f} s",
            flush=True,
        )
    kept = [
        {"id": f"A{n:03d}", **e}
        for n, e in enumerate(made, 1)
        if identity_unseen.written(e["address"], e["text"])
    ]
    SET_PATH.write_text(
        json.dumps(kept, ensure_ascii=False, indent=1), encoding="utf-8"
    )
    print(f"{len(kept)} CVs with their address")


def pasted_entries() -> list[dict]:
    """The CVs another author wrote, from `address_set_gemini*.json`."""
    found = []
    for path in sorted(WORK.glob("address_set_gemini*.json")):
        text = path.read_text(encoding="utf-8")
        read = entries_of(text[text.find("{") : text.rfind("}") + 1])
        if not read:
            raise ValueError(f"{path.name}: no CV could be read")
        found += read
    return [
        {"id": f"G{n:03d}", **e, "author": "gemini"}
        for n, e in enumerate(found, 1)
        if identity_unseen.written(e["address"], e["text"])
    ]


def new_entries() -> list[dict]:
    """The CVs of the second round, both authors."""
    kept = []
    if SET_PATH.exists():
        kept = json.loads(SET_PATH.read_text(encoding="utf-8"))
    return kept + pasted_entries()


def new_cases() -> list[dict]:
    """The second round as text."""
    return [
        case("new", n, e["text"], e["address"])
        | {
            "others": e["other_addresses"],
            "language": e["language"],
            "author": e.get("author", ""),
        }
        for n, e in enumerate(new_entries())
    ]


def page_cases() -> list[dict]:
    """The same CVs as read from drawn pages (`pages`), if they were."""
    if not PAGES_PATH.exists():
        return []
    read = json.loads(PAGES_PATH.read_text(encoding="utf-8"))
    return [
        case("pages", n, r["text"], r["address"])
        | {
            "others": r["others"],
            "language": r["language"],
            "author": r["author"],
        }
        for n, r in enumerate(read)
    ]


def pages() -> None:
    """Draw each CV of the second round as pages and read them.

    They are read as the application reads a file; the texts are kept.
    """
    WORK.mkdir(parents=True, exist_ok=True)
    done = []
    entries = new_entries()
    for number, entry in enumerate(entries, 1):
        pdf = format_pdf.make_pdf(entry["text"], "single")
        read = ocr.read_cv(pdf).text
        done.append(
            {
                "text": read,
                "address": entry["address"],
                "others": entry["other_addresses"],
                "language": entry["language"],
                "author": entry.get("author", ""),
            }
        )
        PAGES_PATH.write_text(json.dumps(done, ensure_ascii=False), "utf-8")
        print(f"progress pages: {number}/{len(entries)}", flush=True)
    ocr.unload_model()


def all_cases() -> list[dict]:
    """Every text of every set."""
    return (
        name_cases()
        + unseen_cases()
        + holdout_cases()
        + column_cases()
        + new_cases()
        + page_cases()
        + clean_cases()
    )


def make() -> None:
    """Write the texts after each version of the rules, for the models."""
    old = old_rules()
    cases = []
    for item in all_cases():
        for rules, module in (("old", old), ("today", detect)):
            content = module.separate(item["text"]).content
            cases.append(
                {
                    **item,
                    "id": f"{rules}:{item['id']}",
                    "rules": rules,
                    "after_rules": content,
                }
            )
    WORK.mkdir(parents=True, exist_ok=True)
    INPUTS.write_text(
        json.dumps(
            {"labels": list(ner_trial.LABELS), "cases": cases},
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    count = {g: sum(c["set"] == g for c in cases) // 2 for g in SETS}
    print(f"wrote {INPUTS}: {count}")


def flat(text: str) -> str:
    """A text with case and spacing set aside."""
    return " ".join(text.casefold().split())


def street_of(address: str) -> str:
    """The part of an address before its first comma."""
    return flat(address.split(",")[0])


def left(address: str, content: str) -> bool:
    """Tell whether the street of an address is still in a content."""
    return bool(address) and street_of(address) in flat(content)


def long_words(text: str) -> Counter:
    """The words of four letters or more of a text, counted."""
    return Counter(re.findall(r"[^\W\d_]{4,}", flat(text)))


def in_part(address: str, original: str, content: str) -> bool:
    """Tell whether a long word of the street itself is still in a content.

    A word the CV holds elsewhere too ("Sokak" in a line of work) counts
    only when more of it is left than stood outside the address.
    """
    if not address:
        return False
    own = long_words(address)
    elsewhere = long_words(original) - own
    seen = long_words(content)
    return any(
        seen[word] > elsewhere[word] for word in long_words(street_of(address))
    )


def wrong_cut(piece: str, address: str) -> bool:
    """Tell whether a cut piece shares nothing with the street."""
    mine = set(re.findall(r"\w+", street_of(address))) if address else set()
    return not mine & set(re.findall(r"\w+", flat(piece)))


def measured(item: dict, spans: list[dict], threshold: float | None) -> dict:
    """What a content holds after the cuts of the address spans.

    With no threshold nothing is cut: the rules alone.
    """
    content = item["after_rules"]
    chosen = [
        s
        for s in spans
        if threshold is not None
        and s["label"] == LABEL
        and s["score"] >= threshold
        and tagger.usable(s, content)
    ]
    others = [flat(o) for o in item.get("others", [])]
    mine = set(re.findall(r"\w+", flat(item["address"])))
    town = theirs = stray = 0
    for s in tagger.merged(chosen):
        piece = content[s["start"] : s["end"]]
        if not wrong_cut(piece, item["address"]):
            continue
        words = set(re.findall(r"\w+", flat(piece)))
        if mine & words:
            town += 1
        elif any(flat(piece) in o or o in flat(piece) for o in others):
            theirs += 1
        else:
            stray += 1
    after = tagger.cut(content, chosen, threshold or 1.0)
    return {
        "set": item["set"],
        "address": bool(item["address"]),
        "left": left(item["address"], after),
        "part": in_part(item["address"], item["text"], after),
        "wrong": stray,
        "town": town,
        "others_cut": theirs,
        "language": item.get("language", ""),
        "wrong_cv": stray + town + theirs > 0,
        "stray_cv": stray > 0,
        "dates": experience.years_shown(content, TODAY)
        != experience.years_shown(after, TODAY),
    }


def ways(predictions: dict, cases: list[dict]):
    """Every way of finding: its name and the measures of its texts."""
    for rules in ("old", "today"):
        mine = [c for c in cases if c["rules"] == rules]
        yield rules, "none", None, [measured(c, [], None) for c in mine]
        for model in MODELS:
            if model not in predictions["models"]:
                continue
            spans = {
                r["id"]: r["spans"]
                for r in predictions["models"][model]["cases"]
            }
            for threshold in THRESHOLDS:
                rows = [measured(c, spans[c["id"]], threshold) for c in mine]
                yield rules, model, threshold, rows


def row_of(rules: str, model: str, threshold, rows: list[dict]) -> str:
    """One line of the table."""
    cells = [rules, model, "-" if threshold is None else str(threshold)]
    for group in SETS[:-1]:
        mine = [r for r in rows if r["set"] == group and r["address"]]
        if group == "pages" and not mine:
            cells.append("-")
            continue
        cells.append(
            f"{sum(r['left'] for r in mine)} / "
            f"{sum(r['part'] for r in mine)} of {len(mine)}"
        )
    clean = [r for r in rows if r["set"] == "clean"]
    other = [r for r in rows if r["set"] != "clean"]
    cells += [
        f"{sum(r['wrong_cv'] for r in clean)} of {len(clean)}",
        str(sum(r["town"] for r in other)),
        str(sum(r["others_cut"] for r in other)),
        str(sum(r["wrong"] for r in other)),
        str(sum(r["dates"] for r in rows)),
    ]
    return "| " + " | ".join(cells) + " |"


HOME = ("English", "Turkish")


def home(language: str) -> bool:
    """Tell whether a CV is in a language the project aims at."""
    return language in HOME


def counts(rows: list[dict], spans: dict | None, threshold) -> list[dict]:
    """The measures of some texts, with a model's spans or with none."""
    return [
        measured(c, spans[c["id"]] if spans else [], threshold) for c in rows
    ]


def language_lines(predictions: dict, cases: list[dict]) -> list[str]:
    """The second round by language, with today's rules."""
    lines = [
        "",
        "## The second round by language (today's rules)",
        "",
        "Streets left / left in part, of the CVs with an address; the last "
        "column counts the CVs with a cut that is no address of theirs, no "
        "town and no other address.",
        "",
        "| Set | Language | CVs | rules alone | openmed 0.9 | openmed 0.8 | "
        "pii 0.5 | CVs with a stray cut, openmed 0.9 |",
        "|---|---|---|---|---|---|---|---|",
    ]
    mine = [c for c in cases if c["rules"] == "today"]
    spans = {
        m: {r["id"]: r["spans"] for r in predictions["models"][m]["cases"]}
        for m in MODELS
        if m in predictions["models"]
    }
    for group in ("new", "pages"):
        found = sorted({c["language"] for c in mine if c["set"] == group})
        for language in [*found, ""]:
            rows = [
                c
                for c in mine
                if c["set"] == group
                and (not language or c["language"] == language)
            ]
            if not rows:
                continue
            cells = []
            for model, threshold in (
                (None, None),
                ("openmed", 0.9),
                ("openmed", 0.8),
                ("pii", 0.5),
            ):
                got = counts(rows, spans.get(model), threshold)
                cells.append(
                    f"{sum(g['left'] for g in got)} / "
                    f"{sum(g['part'] for g in got)}"
                )
                if (model, threshold) == ("openmed", 0.9):
                    stray = sum(g["stray_cv"] for g in got)
            lines.append(
                f"| {group} | {language or 'all'} | {len(rows)} | "
                f"{' | '.join(cells)} | {stray} |"
            )
    return lines


def report(predictions: dict, cases: list[dict]) -> str:
    """Write the counts; no value of any CV."""
    lines = [
        "# A street address found without a list",
        "",
        "`eval/address_trial.py`, made-up text, all of it seen before; the "
        "expectations are in the module. In a set's column: CVs whose "
        "street is left / left in part, of those with an address.",
        "",
        "| Rules | Model | Threshold | names | unseen | holdout | column | "
        "new | pages | Clean CVs wrongly cut | Towns cut | "
        "Other people's addresses cut | "
        "Other wrong cuts | CVs whose counted years changed |",
        "|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|",
    ]
    lines += [row_of(*way) for way in ways(predictions, cases)]
    lines += language_lines(predictions, cases)
    lines += [
        "",
        "## Recommendation",
        "",
        "Not adopted. Today's rules leave almost no English or Turkish "
        "street, and 87 in 100 of the streets of the other languages "
        "(second round). openmed at the threshold fixed beforehand (0.9) "
        "leaves 32 in 100 of those, at 0.8 10 in 100; it costs 2.7 GB on the "
        "GPU, which slows the OCR model 3.3 times, so it would run on the "
        "processor (0.5 s a CV). Whether other languages are in scope, and "
        "whether to extend the lists or add a model for them, is for a "
        "decision; the counts and the conditions are in the module.",
        "",
        "## Limits",
        "",
        "- The first four sets were seen before and the thresholds are read "
        "off them; the second round is new, but 0.8 was looked at "
        "afterwards.",
        "- The second round holds 92 CVs, 72 of them written by a local "
        "model with simple, often placeholder, addresses and 20 by Gemini "
        "in two languages; the cloud model did not answer (429).",
        "- Made-up text; pages are drawn in one font. The unseen rounds and "
        "the models are kept outside the repository: the second round and "
        "its pages are not, but the first four sets and the models are.",
        "- The other addresses of the CVs are labelled by their writers, not "
        "checked.",
        "- Alone, a model's GPU memory slows the OCR model 3.3 times "
        "(measured 2026-12-01 beside it, by hand, not in this report).",
    ]
    lines += [
        "",
        "| Model | Run on | Seconds a text, all texts | Peak GPU memory, MB "
        "| Load, seconds |",
        "|---|---|---|---|---|",
    ]
    lines += [
        f"| {name} | {run['device']} | {run['seconds_per_text']:.2f} | "
        f"{run['peak_mb']} | {run['load_seconds']:.1f} |"
        for name, run in predictions["models"].items()
        if name in MODELS
    ]
    return "\n".join([*lines, ""])


def score() -> None:
    """Count the predictions and write the report."""
    inputs = json.loads(INPUTS.read_text(encoding="utf-8"))
    predictions = json.loads(PREDICTIONS.read_text(encoding="utf-8"))
    text = report(predictions, inputs["cases"])
    REPORT_PATH.write_text(text, encoding="utf-8")
    print(text)


def main(argv: list[str] | None = None) -> int:
    """Write the texts or count the predictions."""
    cli = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    cli.add_argument(
        "command",
        choices=(
            "make",
            "score",
            "make-set",
            "make-local",
            "pages",
            "prompt",
        ),
    )
    args = cli.parse_args(argv)
    {
        "make": make,
        "score": score,
        "make-set": make_set,
        "make-local": make_local,
        "pages": pages,
        "prompt": lambda: print(prompt_for("Italian and Portuguese", 20)),
    }[args.command]()
    return 0


if __name__ == "__main__":
    sys.exit(main())
