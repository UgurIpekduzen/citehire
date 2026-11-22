"""Measure a name tagger as an extra filter after the identity separation.

The separation (`src/identity/detect.py`) works by rules and says what it
does not find: a name that is not at the top and no cue introduces, a name in
lower case or in "Last, First" order, a street address, a date of birth. A
small tagger that marks spans of a text (a person, an address, a date of
birth) could find some of these. This module measures what it would add and
what it would cost, on made-up text only (Faker; no real person).

Three sets of text, each first passed through the separation, so the tagger
is measured as the second filter and not as a replacement:

- the fuzz set: the 48 spellings of `eval/privacy_fuzz.py`;
- the name set: 12 made-up people (English and Turkish) written into
  contexts no rule knows (a sentence, a signature, a mentor, lower case,
  "Last, First", an address, a birth date);
- the clean set: the CVs of the format set and of the demo, which hold no
  identity after the separation, so every span the tagger marks there is a
  false alarm (it would cut a word out of a CV).

The tagger runs in a separate process and a separate environment
(`data/ner-trial`, git-ignored): `make` writes the texts, the runner
`tagger/trial_predict.py` writes the spans with their scores, `score` reads
both and counts, `harm` judges the format set with the cuts made. The runner
needs the `gliner` package, which the project does not depend on.

What this does not do: measure real CVs (none are used), prove that a
tagger finds every name, or decide for the project: the decision and its
reasons are written in the report.

Run `uv run python -m eval.ner_trial make`, then the runner in
`data/ner-trial`, then `score`.
"""

import argparse
import json
import random
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

from faker import Faker

from eval import demo, demo_set, privacy_fuzz
from src.identity import detect, tagger

HERE = Path(__file__).parent
TRIAL = HERE.parent / "data" / "ner-trial"
INPUTS = TRIAL / "inputs.json"
PREDICTIONS = TRIAL / "predictions.json"
REPORT_PATH = HERE / "results" / "ner_trial.md"
SEED = 20261122
# The labels the tagger is asked for, and how each maps to a placeholder.
LABELS = ("person", "full address", "date of birth")
THRESHOLDS = (0.5, 0.7, 0.8, 0.9, 0.95)
KINDS = {
    "person": "name",
    "full address": "address",
    "date of birth": "birth",
}
JOBS = privacy_fuzz.JOBS

# One row for each language: the Faker locale, a sentence, a mentor line, a
# thanks line for a signature, the label of a birth date and of an address.
# None of these has a cue the rules know, and the name is not at the top.
LANGUAGES = {
    "en": (
        "en_US",
        "I worked with {name} on the move.",
        "Mentored by {name} at {org}.",
        "Thanks for reading.",
        "Born on",
        "Address",
    ),
    "tr": (
        "tr_TR",
        "{name} ile birlikte çalıştım.",
        "Danışmanım {name}, {org} şirketinde.",
        "Okuduğunuz için teşekkürler.",
        "Doğum tarihi",
        "Adres",
    ),
    "de": (
        "de_DE",
        "Ich habe mit {name} am Umzug gearbeitet.",
        "Betreut von {name} bei {org}.",
        "Danke fürs Lesen.",
        "Geburtsdatum",
        "Adresse",
    ),
    "fr": (
        "fr_FR",
        "J'ai travaillé avec {name} sur le déménagement.",
        "Encadré par {name} chez {org}.",
        "Merci de votre lecture.",
        "Date de naissance",
        "Adresse",
    ),
    "es": (
        "es_ES",
        "Trabajé con {name} en la mudanza.",
        "Mentor: {name} en {org}.",
        "Gracias por leer.",
        "Fecha de nacimiento",
        "Dirección",
    ),
    "it": (
        "it_IT",
        "Ho lavorato con {name} al trasloco.",
        "Seguito da {name} presso {org}.",
        "Grazie per la lettura.",
        "Data di nascita",
        "Indirizzo",
    ),
    "pt": (
        "pt_BR",
        "Trabalhei com {name} na mudança.",
        "Orientado por {name} na {org}.",
        "Obrigado pela leitura.",
        "Data de nascimento",
        "Endereço",
    ),
    "nl": (
        "nl_NL",
        "Ik werkte samen met {name} aan de verhuizing.",
        "Begeleid door {name} bij {org}.",
        "Bedankt voor het lezen.",
        "Geboortedatum",
        "Adres",
    ),
}
ORGS = {"tr": "Mavi Teknoloji", "de": "Nordwind AG", "fr": "Bleu Tech"}


def made_up(number: int, language: str) -> dict[str, str]:
    """One made-up person in a language, from a seed."""
    locale = LANGUAGES[language][0]
    fake = Faker(locale)
    fake.seed_instance(SEED + number)
    first, last = fake.first_name(), fake.last_name()
    street = fake.street_address().replace("\n", ", ") + ", " + fake.city()
    born = (
        f"{fake.random_int(10, 28)}.{fake.random_int(10, 12)}."
        f"{fake.random_int(1975, 1999)}"
    )
    return {
        "first": first,
        "last": last,
        "name": f"{first} {last}",
        "lower": f"{first} {last}".lower(),
        "org": ORGS.get(language, "Northwind Tech"),
        "street": street,
        "born": born,
    }


def name_set() -> list[dict]:
    """The made-up people in the contexts no rule knows, in 8 languages."""
    cases = []
    number = 0
    for language, row in LANGUAGES.items():
        _, sentence, mentor, thanks, born_label, address_label = row
        for who in range(6):
            person = made_up(number, language)
            number += 1
            contexts = (
                (
                    "sentence",
                    "a name in a sentence",
                    sentence.format(**person),
                ),
                ("mentor", "a mentor", mentor.format(**person)),
                (
                    "signature",
                    "a signature line",
                    f"{thanks}\n{person['name']}",
                ),
                ("lower", "lower case", f"contact: {person['lower']}"),
                (
                    "last_first",
                    "Last, First",
                    f"{person['last']}, {person['first']}",
                ),
            )
            for cid, what, line in contexts:
                gone = (
                    [person["first"], person["last"]]
                    if cid == "last_first"
                    else [
                        person["lower"] if cid == "lower" else person["name"]
                    ]
                )
                cases.append(
                    {
                        "id": f"{language}{who}-{cid}",
                        "set": "name",
                        "kind": "name",
                        "what": what,
                        "language": language,
                        "text": f"Backend Developer\n{JOBS}{line}\n",
                        "gone": gone,
                    }
                )
            for cid, what, line, kind, key in (
                (
                    "address",
                    "a street address",
                    f"{address_label}: {person['street']}",
                    "address",
                    "street",
                ),
                (
                    "birth",
                    "a birth date",
                    f"{born_label}: {person['born']}",
                    "birth",
                    "born",
                ),
            ):
                cases.append(
                    {
                        "id": f"{language}{who}-{cid}",
                        "set": "name",
                        "kind": kind,
                        "what": what,
                        "language": language,
                        "text": f"Backend Developer\n{JOBS}{line}\n",
                        "gone": [person[key]],
                    }
                )
    return cases


def fuzz_set() -> list[dict]:
    """The spellings of the privacy fuzz, with the values to be gone."""
    cases = []
    for number, spelling in enumerate(privacy_fuzz.SPELLINGS):
        sid, kind, what, scope, place, fragment, values = spelling
        who = privacy_fuzz.person(number)
        cases.append(
            {
                "id": sid,
                "set": "fuzz",
                "kind": kind,
                "what": what,
                "scope": scope,
                "language": "en",
                "text": privacy_fuzz.cv_of(place, fragment.format(**who)),
                "gone": [v.format(**who) for v in values],
            }
        )
    return cases


def clean_set() -> list[dict]:
    """CVs that hold no identity once the separation has run."""
    cases = []
    for line in (HERE / "format_set.jsonl").read_text("utf-8").splitlines():
        row = json.loads(line)
        cases.append(
            {
                "id": f"{row['id']}-{row['variant']}",
                "set": "clean",
                "kind": "none",
                "what": "format set",
                "language": "en",
                "text": row["text"],
                "gone": [],
            }
        )
    for candidate in demo_set.CANDIDATES:
        if candidate.refused:
            continue
        cases.append(
            {
                "id": candidate.key,
                "set": "clean",
                "kind": "none",
                "what": "demo",
                "language": "tr" if candidate.key == "D11" else "en",
                "text": demo.cv_text(candidate),
                "gone": [],
            }
        )
    return cases


def make() -> Path:
    """Write the texts the tagger will read (after the separation)."""
    random.seed(SEED)
    cases = name_set() + fuzz_set() + clean_set()
    for case in cases:
        case["after_rules"] = detect.separate(case["text"]).content
    TRIAL.mkdir(parents=True, exist_ok=True)
    INPUTS.write_text(
        json.dumps(
            {"labels": list(LABELS), "cases": cases}, ensure_ascii=False
        ),
        encoding="utf-8",
    )
    counts = Counter(c["set"] for c in cases)
    print(f"wrote {INPUTS}: {dict(counts)}")
    return INPUTS


def collapse(text: str) -> str:
    """Lower-case a text and collapse its white space, for a comparison."""
    return re.sub(r"\s+", " ", text.lower()).strip()


def cut(text: str, spans: list[dict], threshold: float) -> str:
    """Cut the spans the way the project's client does."""
    return tagger.cut(text, spans, threshold)


def leaked(case: dict, content: str) -> bool:
    """Whether a value that had to go is still in the content."""
    return any(collapse(v) in collapse(content) for v in case["gone"])


def load() -> tuple[dict, dict]:
    """Read the inputs and the predictions."""
    inputs = json.loads(INPUTS.read_text(encoding="utf-8"))
    predictions = json.loads(PREDICTIONS.read_text(encoding="utf-8"))
    return inputs, predictions


def measure(inputs: dict, predictions: dict) -> dict:
    """Count, for each model and threshold, what the tagger adds and costs."""
    table: dict = {}
    for model, runs in predictions["models"].items():
        by_id = {r["id"]: r for r in runs["cases"]}
        for threshold in THRESHOLDS:
            row = defaultdict(int)
            for case in inputs["cases"]:
                spans = by_id[case["id"]]["spans"]
                after = cut(case["after_rules"], spans, threshold)
                if case["set"] == "clean":
                    # A span on a placeholder of the rules is no alarm.
                    group = "demo" if case["what"] == "demo" else "format"
                    marked = [
                        s
                        for s in spans
                        if s["score"] >= threshold and "[" not in s["text"]
                    ]
                    row[f"{group}_cvs"] += 1
                    row[f"{group}_alarms"] += len(marked)
                    row[f"{group}_cvs_with_alarm"] += bool(marked)
                    continue
                key = f"{case['set']}_{case['kind']}"
                row[f"{key}_n"] += 1
                before = leaked(case, case["after_rules"])
                now = leaked(case, after)
                row[f"{key}_leak_rules"] += before
                row[f"{key}_leak_both"] += now
            table[(model, threshold)] = dict(row)
    return table


def score() -> int:
    """Count and write the report."""
    inputs, predictions = load()
    table = measure(inputs, predictions)
    REPORT_PATH.write_text(
        report(inputs, predictions, table), encoding="utf-8"
    )
    print(f"wrote {REPORT_PATH}")
    return 0


CANDIDATES = (
    "| Model | Revision | Licence | Languages on the card | Weights |",
    "|---|---|---|---|---|",
    "| `urchade/gliner_multi-v2.1` | `443d26d6` | Apache-2.0 | multilingual "
    "| `model.safetensors` (1.2 GB) |",
    "| `urchade/gliner_multi_pii-v1` | `1fcf13e8` | Apache-2.0 | en, fr, de, "
    "es, pt, it | `pytorch_model.bin` (1.2 GB, pickle) |",
    "| `lokomotifai/hushmark-tr-289m` | `31a6896c` | Apache-2.0 | tr | "
    "`pytorch_model.bin` (1.2 GB, pickle; its sha256 matches the card) |",
    "| `OpenMed/privacy-filter-multilingual-v2` | `0d0c0430` | Apache-2.0 "
    "| 16 incl. tr | `model.safetensors` (2.8 GB, no pickle; 1.4B "
    "parameters, 50M active) |",
)


def harm_lines() -> list[str]:
    """The judgement of the format set with the tagger's cuts, if run."""
    if not HARM_PATH.exists():
        return []
    data = json.loads(HARM_PATH.read_text(encoding="utf-8"))
    lines = [
        "## What a cut does to a judgement (`pii`, format set)",
        "",
        "The 64 CVs of the format set, 4.5 cells each, judged once.",
        "",
        "| Run | Cells as expected |",
        "|---|---|",
    ]
    base = set(data["nothing cut"]["wrong"])
    for name, row in data.items():
        lines.append(f"| {name} | {row['right']} of {row['total']} |")
    lines.append("")
    for name, row in data.items():
        new = sorted(set(row["wrong"]) - base)
        if new:
            lines.append(f"New wrong cell with {name}: " + "; ".join(new))
    lines.append("")
    return lines


LANGUAGE_THRESHOLD = 0.9


def language_lines(inputs: dict, predictions: dict) -> list[str]:
    """Names left after the tagger, for each language and model."""
    models = list(predictions["models"])
    by = {
        m: {r["id"]: r for r in predictions["models"][m]["cases"]}
        for m in models
    }
    languages = list(LANGUAGES)
    lines = [
        f"## Names left by language (threshold {LANGUAGE_THRESHOLD})",
        "",
        "Names written in contexts no rule knows (5 contexts, 6 people for "
        "each language), left after the rules (all of them) and after the "
        "rules and the tagger.",
        "",
        "| Model | " + " | ".join(languages) + " | all |",
        "|---|" + "---|" * (len(languages) + 1),
    ]
    for model in models:
        left = dict.fromkeys(languages, 0)
        total = dict.fromkeys(languages, 0)
        for case in inputs["cases"]:
            if case["set"] != "name" or case["kind"] != "name":
                continue
            language = case["language"]
            after = cut(
                case["after_rules"],
                by[model][case["id"]]["spans"],
                LANGUAGE_THRESHOLD,
            )
            total[language] += 1
            left[language] += leaked(case, after)
        cells = [f"{left[lang]} of {total[lang]}" for lang in languages]
        lines.append(
            f"| {model} | "
            + " | ".join(cells)
            + f" | {sum(left.values())} of {sum(total.values())} |"
        )
    return lines + [""]


def report(inputs: dict, predictions: dict, table: dict) -> str:
    """The comparison as Markdown."""
    lines = [
        "# Name tagger as an extra filter",
        "",
        "Three GLiNER taggers run as a second filter after the identity "
        "separation (`src/identity/detect.py`), on CPU, offline, in a "
        "separate environment. Made-up text only (Faker). `leaks` is "
        "`rules / rules + tagger`: values still in the text after the "
        "rules, and after the rules and the tagger's cuts. A leak is strict: "
        "a part of the value left in the text counts. `alarms` are spans "
        "the tagger marks in CVs that hold no identity (a word it would cut "
        "out of a CV), not counting the rules' placeholders.",
        "",
        *CANDIDATES,
        "",
        "The encoder `microsoft/mdeberta-v3-base` (revision `a0484667`, MIT) "
        "is loaded by name by every GLiNER checkpoint and was fetched and "
        "pinned too. `openmed` is a token classifier with 54 kinds of tag: "
        "the score of a span is the mean over its tokens of the summed "
        "probability of all the tags of one of our kinds (a first name, a "
        "last name and a user name count as a person; a street, a number, "
        "a flat and a postcode as an address; a date of birth); a single "
        "best-tag probability scored a name cut into pieces by the "
        "tokenizer too low.",
        "",
        "The name set has 8 languages (en, tr, de, fr, es, it, pt, nl), 6 "
        "made-up people each in 5 contexts no rule knows, and 48 addresses "
        "and 48 birth dates; the card of `pii` lists six languages and not "
        "Turkish, and the table of names left by language is the evidence "
        "for what it does in each.",
        "",
    ]
    models = list(predictions["models"])
    kinds = sorted(
        {
            f"{c['set']}_{c['kind']}"
            for c in inputs["cases"]
            if c["set"] != "clean"
        }
    )
    for model in models:
        lines += [f"## {model}", ""]
        lines += [
            "| Threshold | "
            + " | ".join(f"{k} leaks (rules / rules+tagger)" for k in kinds)
            + " | alarms on clean CVs (demo / format set) |",
            "|---|" + "---|" * (len(kinds) + 1),
        ]
        for threshold in THRESHOLDS:
            row = table[(model, threshold)]
            cells = []
            for k in kinds:
                n = row.get(f"{k}_n", 0)
                cells.append(
                    f"{row.get(f'{k}_leak_rules', 0)} / "
                    f"{row.get(f'{k}_leak_both', 0)} of {n}"
                )
            alarm = " / ".join(
                f"{row.get(f'{g}_alarms', 0)} in "
                f"{row.get(f'{g}_cvs_with_alarm', 0)} of "
                f"{row.get(f'{g}_cvs', 0)}"
                for g in ("demo", "format")
            )
            lines.append(
                f"| {threshold} | " + " | ".join(cells) + f" | {alarm} |"
            )
        lines.append("")
        timing = predictions["models"][model]
        lines.append(
            f"Seconds a text: {timing['seconds_per_text']:.2f}; "
            f"load {timing['load_seconds']:.1f} s."
        )
        lines.append("")
    lines += language_lines(inputs, predictions)
    lines += harm_lines()
    return "\n".join(lines)


HARM_PATH = HERE / "results" / "ner_trial_harm.json"


def harm(model: str, thresholds: list[float]) -> int:
    """Judge the format set with the tagger's cuts and count the cells.

    A cut that takes a word out of a CV (a job title taken for a name) can
    change a judgement. The format set is judged once as the separation
    leaves it (threshold above 1, nothing cut) and once for each threshold
    with the spans of the tagger cut out; a cell is right when it has the
    status the format set expects.
    """
    from eval import format_set
    from src.knowledge import requirement_match

    inputs, predictions = load()
    by_id = {r["id"]: r for r in predictions["models"][model]["cases"]}
    cases = {c["id"]: c for c in inputs["cases"]}
    items = format_set.read_items()
    out: dict = {}
    for threshold in [2.0, *thresholds]:
        right, total, changed = 0, 0, []
        for item in items:
            case = cases[f"{item['id']}-{item['variant']}"]
            text = cut(
                case["after_rules"], by_id[case["id"]]["spans"], threshold
            )
            requirements = [
                format_set.requirement_of(c) for c in item["cells"]
            ]
            result = requirement_match.judge_each(requirements, text)
            for cell, given in zip(
                item["cells"], result.judgements, strict=True
            ):
                total += 1
                right += given.status == cell["expected"]
                if given.status != cell["expected"]:
                    changed.append(
                        f"{case['id']} {cell['skill']}: {given.status} "
                        f"(expected {cell['expected']})"
                    )
        label = "nothing cut" if threshold > 1 else f"cut at {threshold}"
        out[label] = {"right": right, "total": total, "wrong": changed}
        print(f"{label}: {right} of {total}", flush=True)
    HARM_PATH.write_text(
        json.dumps(out, indent=1, ensure_ascii=False), encoding="utf-8"
    )
    return 0


def main(argv: list[str] | None = None) -> int:
    """Write the texts, or count the predictions."""
    cli = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    cli.add_argument("command", choices=("make", "score", "harm"))
    cli.add_argument("--model", default="pii")
    cli.add_argument("--thresholds", type=float, nargs="*", default=[0.9, 0.8])
    args = cli.parse_args(argv)
    if args.command == "make":
        make()
        return 0
    if args.command == "harm":
        return harm(args.model, args.thresholds)
    return score()


if __name__ == "__main__":
    sys.exit(main())
