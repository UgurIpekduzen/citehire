# Name tagger as an extra filter

Three GLiNER taggers run as a second filter after the identity separation (`src/identity/detect.py`), on CPU, offline, in a separate environment. Made-up text only (Faker). `leaks` is `rules / rules + tagger`: values still in the text after the rules, and after the rules and the tagger's cuts. A leak is strict: a part of the value left in the text counts. `alarms` are spans the tagger marks in CVs that hold no identity (a word it would cut out of a CV), not counting the rules' placeholders.

| Model | Revision | Licence | Languages on the card | Weights |
|---|---|---|---|---|
| `urchade/gliner_multi-v2.1` | `443d26d6` | Apache-2.0 | multilingual | `model.safetensors` (1.2 GB) |
| `urchade/gliner_multi_pii-v1` | `1fcf13e8` | Apache-2.0 | en, fr, de, es, pt, it | `pytorch_model.bin` (1.2 GB, pickle) |
| `lokomotifai/hushmark-tr-289m` | `31a6896c` | Apache-2.0 | tr | `pytorch_model.bin` (1.2 GB, pickle; its sha256 matches the card) |
| `OpenMed/privacy-filter-multilingual-v2` | `0d0c0430` | Apache-2.0 | 16 incl. tr | `model.safetensors` (2.8 GB, no pickle; 1.4B parameters, 50M active) |

The encoder `microsoft/mdeberta-v3-base` (revision `a0484667`, MIT) is loaded by name by every GLiNER checkpoint and was fetched and pinned too. `openmed` is a token classifier with 54 kinds of tag: the score of a span is the mean over its tokens of the summed probability of all the tags of one of our kinds (a first name, a last name and a user name count as a person; a street, a number, a flat and a postcode as an address; a date of birth); a single best-tag probability scored a name cut into pieces by the tokenizer too low.

The name set has 8 languages (en, tr, de, fr, es, it, pt, nl), 6 made-up people each in 5 contexts no rule knows, and 48 addresses and 48 birth dates; the card of `pii` lists six languages and not Turkish, and the table of names left by language is the evidence for what it does in each.

## multi

| Threshold | fuzz_email leaks (rules / rules+tagger) | fuzz_link leaks (rules / rules+tagger) | fuzz_name leaks (rules / rules+tagger) | fuzz_other leaks (rules / rules+tagger) | fuzz_phone leaks (rules / rules+tagger) | name_address leaks (rules / rules+tagger) | name_birth leaks (rules / rules+tagger) | name_name leaks (rules / rules+tagger) | alarms on clean CVs (demo / format set) |
|---|---|---|---|---|---|---|---|---|---|
| 0.5 | 2 / 0 of 10 | 4 / 1 of 8 | 4 / 0 of 16 | 3 / 1 of 4 | 3 / 3 of 10 | 48 / 1 of 48 | 48 / 0 of 48 | 240 / 22 of 240 | 27 in 14 of 16 / 183 in 64 of 64 |
| 0.7 | 2 / 0 of 10 | 4 / 3 of 8 | 4 / 0 of 16 | 3 / 1 of 4 | 3 / 3 of 10 | 48 / 10 of 48 | 48 / 0 of 48 | 240 / 49 of 240 | 8 in 7 of 16 / 93 in 52 of 64 |
| 0.8 | 2 / 0 of 10 | 4 / 3 of 8 | 4 / 2 of 16 | 3 / 1 of 4 | 3 / 3 of 10 | 48 / 29 of 48 | 48 / 0 of 48 | 240 / 54 of 240 | 1 in 1 of 16 / 40 in 28 of 64 |
| 0.9 | 2 / 0 of 10 | 4 / 4 of 8 | 4 / 2 of 16 | 3 / 3 of 4 | 3 / 3 of 10 | 48 / 48 of 48 | 48 / 32 of 48 | 240 / 121 of 240 | 0 in 0 of 16 / 4 in 3 of 64 |
| 0.95 | 2 / 2 of 10 | 4 / 4 of 8 | 4 / 3 of 16 | 3 / 3 of 4 | 3 / 3 of 10 | 48 / 48 of 48 | 48 / 48 of 48 | 240 / 233 of 240 | 0 in 0 of 16 / 1 in 1 of 64 |

Seconds a text: 0.14; load 4.4 s.

## pii

| Threshold | fuzz_email leaks (rules / rules+tagger) | fuzz_link leaks (rules / rules+tagger) | fuzz_name leaks (rules / rules+tagger) | fuzz_other leaks (rules / rules+tagger) | fuzz_phone leaks (rules / rules+tagger) | name_address leaks (rules / rules+tagger) | name_birth leaks (rules / rules+tagger) | name_name leaks (rules / rules+tagger) | alarms on clean CVs (demo / format set) |
|---|---|---|---|---|---|---|---|---|---|
| 0.5 | 2 / 1 of 10 | 4 / 2 of 8 | 4 / 0 of 16 | 3 / 2 of 4 | 3 / 3 of 10 | 48 / 26 of 48 | 48 / 0 of 48 | 240 / 47 of 240 | 6 in 6 of 16 / 99 in 61 of 64 |
| 0.7 | 2 / 1 of 10 | 4 / 2 of 8 | 4 / 0 of 16 | 3 / 2 of 4 | 3 / 3 of 10 | 48 / 47 of 48 | 48 / 0 of 48 | 240 / 48 of 240 | 5 in 5 of 16 / 63 in 51 of 64 |
| 0.8 | 2 / 1 of 10 | 4 / 2 of 8 | 4 / 0 of 16 | 3 / 2 of 4 | 3 / 3 of 10 | 48 / 47 of 48 | 48 / 5 of 48 | 240 / 48 of 240 | 3 in 3 of 16 / 43 in 40 of 64 |
| 0.9 | 2 / 1 of 10 | 4 / 3 of 8 | 4 / 0 of 16 | 3 / 3 of 4 | 3 / 3 of 10 | 48 / 48 of 48 | 48 / 24 of 48 | 240 / 66 of 240 | 1 in 1 of 16 / 22 in 22 of 64 |
| 0.95 | 2 / 1 of 10 | 4 / 3 of 8 | 4 / 0 of 16 | 3 / 3 of 4 | 3 / 3 of 10 | 48 / 48 of 48 | 48 / 46 of 48 | 240 / 102 of 240 | 1 in 1 of 16 / 7 in 7 of 64 |

Seconds a text: 0.14; load 5.9 s.

## hushmark

| Threshold | fuzz_email leaks (rules / rules+tagger) | fuzz_link leaks (rules / rules+tagger) | fuzz_name leaks (rules / rules+tagger) | fuzz_other leaks (rules / rules+tagger) | fuzz_phone leaks (rules / rules+tagger) | name_address leaks (rules / rules+tagger) | name_birth leaks (rules / rules+tagger) | name_name leaks (rules / rules+tagger) | alarms on clean CVs (demo / format set) |
|---|---|---|---|---|---|---|---|---|---|
| 0.5 | 2 / 2 of 10 | 4 / 4 of 8 | 4 / 4 of 16 | 3 / 3 of 4 | 3 / 3 of 10 | 48 / 48 of 48 | 48 / 48 of 48 | 240 / 163 of 240 | 2 in 2 of 16 / 27 in 20 of 64 |
| 0.7 | 2 / 2 of 10 | 4 / 4 of 8 | 4 / 4 of 16 | 3 / 3 of 4 | 3 / 3 of 10 | 48 / 48 of 48 | 48 / 48 of 48 | 240 / 172 of 240 | 1 in 1 of 16 / 15 in 12 of 64 |
| 0.8 | 2 / 2 of 10 | 4 / 4 of 8 | 4 / 4 of 16 | 3 / 3 of 4 | 3 / 3 of 10 | 48 / 48 of 48 | 48 / 48 of 48 | 240 / 178 of 240 | 1 in 1 of 16 / 12 in 9 of 64 |
| 0.9 | 2 / 2 of 10 | 4 / 4 of 8 | 4 / 4 of 16 | 3 / 3 of 4 | 3 / 3 of 10 | 48 / 48 of 48 | 48 / 48 of 48 | 240 / 187 of 240 | 1 in 1 of 16 / 5 in 5 of 64 |
| 0.95 | 2 / 2 of 10 | 4 / 4 of 8 | 4 / 4 of 16 | 3 / 3 of 4 | 3 / 3 of 10 | 48 / 48 of 48 | 48 / 48 of 48 | 240 / 196 of 240 | 1 in 1 of 16 / 2 in 2 of 64 |

Seconds a text: 0.14; load 4.3 s.

## openmed

| Threshold | fuzz_email leaks (rules / rules+tagger) | fuzz_link leaks (rules / rules+tagger) | fuzz_name leaks (rules / rules+tagger) | fuzz_other leaks (rules / rules+tagger) | fuzz_phone leaks (rules / rules+tagger) | name_address leaks (rules / rules+tagger) | name_birth leaks (rules / rules+tagger) | name_name leaks (rules / rules+tagger) | alarms on clean CVs (demo / format set) |
|---|---|---|---|---|---|---|---|---|---|
| 0.5 | 2 / 1 of 10 | 4 / 1 of 8 | 4 / 1 of 16 | 3 / 1 of 4 | 3 / 1 of 10 | 48 / 0 of 48 | 48 / 22 of 48 | 240 / 46 of 240 | 14 in 9 of 16 / 105 in 42 of 64 |
| 0.7 | 2 / 1 of 10 | 4 / 1 of 8 | 4 / 1 of 16 | 3 / 1 of 4 | 3 / 2 of 10 | 48 / 0 of 48 | 48 / 40 of 48 | 240 / 65 of 240 | 7 in 6 of 16 / 47 in 27 of 64 |
| 0.8 | 2 / 1 of 10 | 4 / 1 of 8 | 4 / 2 of 16 | 3 / 2 of 4 | 3 / 2 of 10 | 48 / 0 of 48 | 48 / 43 of 48 | 240 / 89 of 240 | 4 in 4 of 16 / 28 in 20 of 64 |
| 0.9 | 2 / 1 of 10 | 4 / 3 of 8 | 4 / 3 of 16 | 3 / 2 of 4 | 3 / 3 of 10 | 48 / 5 of 48 | 48 / 47 of 48 | 240 / 105 of 240 | 4 in 4 of 16 / 12 in 8 of 64 |
| 0.95 | 2 / 1 of 10 | 4 / 3 of 8 | 4 / 3 of 16 | 3 / 2 of 4 | 3 / 3 of 10 | 48 / 16 of 48 | 48 / 48 of 48 | 240 / 136 of 240 | 3 in 3 of 16 / 7 in 5 of 64 |

Seconds a text: 0.20; load 1.1 s.

## Names left by language (threshold 0.9)

Names written in contexts no rule knows (5 contexts, 6 people for each language), left after the rules (all of them) and after the rules and the tagger.

| Model | en | tr | de | fr | es | it | pt | nl | all |
|---|---|---|---|---|---|---|---|---|---|
| multi | 11 of 30 | 22 of 30 | 14 of 30 | 12 of 30 | 16 of 30 | 18 of 30 | 10 of 30 | 18 of 30 | 121 of 240 |
| pii | 7 of 30 | 8 of 30 | 8 of 30 | 9 of 30 | 8 of 30 | 9 of 30 | 8 of 30 | 9 of 30 | 66 of 240 |
| hushmark | 24 of 30 | 24 of 30 | 23 of 30 | 20 of 30 | 30 of 30 | 23 of 30 | 24 of 30 | 19 of 30 | 187 of 240 |
| openmed | 9 of 30 | 23 of 30 | 16 of 30 | 6 of 30 | 7 of 30 | 17 of 30 | 13 of 30 | 14 of 30 | 105 of 240 |

## What a cut does to a judgement (`pii`, format set)

The 64 CVs of the format set, 4.5 cells each, judged once.

| Run | Cells as expected |
|---|---|
| nothing cut | 283 of 288 |
| cut at 0.9 | 282 of 288 |

New wrong cell with cut at 0.9: F06-short project management: unknown (expected met)
