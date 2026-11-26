"""Runner of the name tagger trial: spans of three models for the trial texts.

Run in an environment that has `gliner` (`data/tagger/.venv` has it) from the
folder `data/ner-trial`, offline, after `python -m eval.ner_trial make` wrote
`inputs.json` there and the three models (`urchade/gliner_multi-v2.1`,
`urchade/gliner_multi_pii-v1`, `lokomotifai/hushmark-tr-289m`) were fetched
into `models/` at the revisions named in `eval/results/ner_trial.md`, each
with its config pointing to the local copy of the encoder. It writes
`predictions.json` (the models of this run replace their own entries and
the others are kept), which `python -m eval.ner_trial score` reads.

It is a research harness, not part of the application: the application's
tagger is `tagger/serve.py`.
"""

import json
import sys
import time

from gliner import GLiNER

MODELS = {
    "multi": "models/multi",
    "pii": "models/pii",
    "hushmark": "models/hushmark",
}
# A token classifier (OpenMed privacy filter, BIOES tags of 54 kinds): the
# kinds that make a span of ours, and how far apart two pieces of a span
# may be (a first and a last name, a street and its number).
TOKEN_MODELS = {"openmed": "models/openmed"}
KIND = {
    "FIRSTNAME": "person",
    "MIDDLENAME": "person",
    "LASTNAME": "person",
    "USERNAME": "person",
    "STREET": "full address",
    "BUILDINGNUMBER": "full address",
    "SECONDARYADDRESS": "full address",
    "ZIPCODE": "full address",
    "DATEOFBIRTH": "date of birth",
}
GAP = {"person": 1, "full address": 3, "date of birth": 1}
PIECE = 1500


def token_spans(model, tokenizer, text: str) -> list[dict]:
    """Spans of one text from a BIOES token classifier, in our labels.

    The score of a token for one of our kinds is the sum of the
    probabilities of every tag of that kind (the begin, inside, end and
    single tags of a first name, a last name and a user name all count for a
    person), not the probability of the one best tag: a name cut into
    several pieces by the tokenizer would otherwise score low whenever the
    tags of its pieces disagree about first or last.
    """
    import torch

    kinds = {}
    for number, tag in model.config.id2label.items():
        kind = KIND.get(tag.split("-", 1)[-1])
        if kind:
            kinds.setdefault(kind, []).append(int(number))
    found = []
    for offset in range(0, max(len(text), 1), PIECE - 100):
        piece = text[offset : offset + PIECE]
        batch = tokenizer(
            piece, return_offsets_mapping=True, return_tensors="pt"
        )
        marks = batch.pop("offset_mapping")[0].tolist()
        with torch.no_grad():
            probs = model(**batch).logits[0].softmax(-1)
        mass = {k: probs[:, ids].sum(-1).tolist() for k, ids in kinds.items()}
        for at, (start, end) in enumerate(marks):
            if end == start:
                continue
            kind = max(mass, key=lambda k: mass[k][at])
            if mass[kind][at] >= 0.5:
                found.append(
                    (start + offset, end + offset, kind, mass[kind][at])
                )
        if offset + PIECE >= len(text):
            break
    found.sort()
    spans: list[dict] = []
    members: list[list[float]] = []
    for start, end, kind, top in found:
        last = spans[-1] if spans else None
        if last and last["label"] == kind and start - last["end"] <= GAP[kind]:
            last["end"] = max(last["end"], end)
            members[-1].append(top)
        else:
            spans.append({"start": start, "end": end, "label": kind})
            members.append([top])
    for span, scores in zip(spans, members, strict=True):
        span["score"] = round(sum(scores) / len(scores), 4)
        span["text"] = text[span["start"] : span["end"]]
    return spans


def main() -> int:
    """Predict the spans of every trial text with each chosen model."""
    with open("inputs.json", encoding="utf-8") as handle:
        inputs = json.load(handle)
    labels = inputs["labels"]
    out: dict = {"models": {}}
    try:
        with open("predictions.json", encoding="utf-8") as handle:
            out = json.load(handle)
    except FileNotFoundError:
        pass
    for name in sys.argv[1:] or list(MODELS):
        started = time.time()
        if name in TOKEN_MODELS:
            from transformers import (
                AutoModelForTokenClassification,
                AutoTokenizer,
            )

            tokenizer = AutoTokenizer.from_pretrained(TOKEN_MODELS[name])
            model = AutoModelForTokenClassification.from_pretrained(
                TOKEN_MODELS[name]
            ).eval()
        else:
            model = GLiNER.from_pretrained(MODELS[name], local_files_only=True)
        load = time.time() - started
        runs = []
        started = time.time()
        total = len(inputs["cases"])
        for done, case in enumerate(inputs["cases"], 1):
            if name in TOKEN_MODELS:
                spans = token_spans(model, tokenizer, case["after_rules"])
            else:
                found = model.predict_entities(
                    case["after_rules"], labels, threshold=0.3
                )
                spans = [
                    {
                        "start": e["start"],
                        "end": e["end"],
                        "label": e["label"],
                        "score": round(float(e["score"]), 4),
                        "text": e["text"],
                    }
                    for e in found
                ]
            runs.append({"id": case["id"], "spans": spans})
            if done % 25 == 0 or done == total:
                # `task follow` reads lines that start with "progress ".
                spent = time.time() - started
                left = spent / done * (total - done)
                print(
                    f"progress {name} spans: {done}/{total}, "
                    f"{spent:.0f} s spent, about {left:.0f} s left",
                    flush=True,
                )
        out["models"][name] = {
            "cases": runs,
            "load_seconds": load,
            "seconds_per_text": (time.time() - started) / len(runs),
        }
        print(name, "done", flush=True)
    with open("predictions.json", "w", encoding="utf-8") as handle:
        json.dump(out, handle, ensure_ascii=False)
    return 0


if __name__ == "__main__":
    sys.exit(main())
