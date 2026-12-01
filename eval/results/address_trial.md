# A street address found without a list

`eval/address_trial.py`, made-up text, all of it seen before; the expectations are in the module. In a set's column: CVs whose street is left / left in part, of those with an address.

| Rules | Model | Threshold | names | unseen | holdout | column | new | pages | Clean CVs wrongly cut | Towns cut | Other people's addresses cut | Other wrong cuts | CVs whose counted years changed |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| old | none | - | 30 / 25 of 48 | 90 / 131 of 323 | 0 / 0 of 5 | 18 / 84 of 108 | 69 / 65 of 92 | 69 / 65 of 92 | 0 of 80 | 0 | 0 | 0 | 0 |
| old | openmed | 0.5 | 0 / 1 of 48 | 4 / 22 of 323 | 0 / 0 of 5 | 3 / 59 of 108 | 5 / 7 of 92 | 5 / 7 of 92 | 3 of 80 | 251 | 74 | 139 | 0 |
| old | openmed | 0.7 | 0 / 1 of 48 | 6 / 26 of 323 | 0 / 0 of 5 | 6 / 64 of 108 | 5 / 9 of 92 | 8 / 8 of 92 | 1 of 80 | 242 | 62 | 73 | 0 |
| old | openmed | 0.8 | 1 / 2 of 48 | 6 / 30 of 323 | 0 / 0 of 5 | 9 / 68 of 108 | 7 / 10 of 92 | 8 / 8 of 92 | 1 of 80 | 233 | 58 | 37 | 0 |
| old | openmed | 0.9 | 3 / 4 of 48 | 11 / 39 of 323 | 0 / 0 of 5 | 14 / 72 of 108 | 22 / 17 of 92 | 23 / 18 of 92 | 0 of 80 | 204 | 49 | 16 | 0 |
| old | openmed | 0.95 | 12 / 10 of 48 | 18 / 54 of 323 | 0 / 0 of 5 | 17 / 77 of 108 | 29 / 28 of 92 | 32 / 28 of 92 | 0 of 80 | 174 | 44 | 11 | 0 |
| old | pii | 0.5 | 21 / 17 of 48 | 24 / 27 of 323 | 0 / 0 of 5 | 18 / 63 of 108 | 49 / 46 of 92 | 49 / 46 of 92 | 0 of 80 | 28 | 0 | 21 | 0 |
| old | pii | 0.7 | 30 / 25 of 48 | 66 / 89 of 323 | 0 / 0 of 5 | 18 / 73 of 108 | 58 / 53 of 92 | 58 / 53 of 92 | 0 of 80 | 10 | 0 | 11 | 0 |
| old | pii | 0.8 | 30 / 25 of 48 | 80 / 119 of 323 | 0 / 0 of 5 | 18 / 75 of 108 | 67 / 60 of 92 | 67 / 60 of 92 | 0 of 80 | 4 | 0 | 4 | 0 |
| old | pii | 0.9 | 30 / 25 of 48 | 88 / 129 of 323 | 0 / 0 of 5 | 18 / 82 of 108 | 69 / 65 of 92 | 69 / 65 of 92 | 0 of 80 | 0 | 0 | 0 | 0 |
| old | pii | 0.95 | 30 / 25 of 48 | 89 / 130 of 323 | 0 / 0 of 5 | 18 / 84 of 108 | 69 / 65 of 92 | 69 / 65 of 92 | 0 of 80 | 0 | 0 | 0 | 0 |
| today | none | - | 27 / 22 of 48 | 4 / 4 of 323 | 0 / 0 of 5 | 0 / 2 of 108 | 60 / 56 of 92 | 60 / 56 of 92 | 0 of 80 | 0 | 0 | 0 | 0 |
| today | openmed | 0.5 | 0 / 1 of 48 | 4 / 4 of 323 | 0 / 0 of 5 | 0 / 2 of 108 | 5 / 8 of 92 | 5 / 8 of 92 | 3 of 80 | 155 | 70 | 109 | 0 |
| today | openmed | 0.7 | 0 / 1 of 48 | 4 / 4 of 323 | 0 / 0 of 5 | 0 / 2 of 108 | 5 / 10 of 92 | 8 / 9 of 92 | 1 of 80 | 142 | 55 | 56 | 0 |
| today | openmed | 0.8 | 1 / 2 of 48 | 4 / 4 of 323 | 0 / 0 of 5 | 0 / 2 of 108 | 7 / 11 of 92 | 9 / 9 of 92 | 1 of 80 | 132 | 51 | 23 | 0 |
| today | openmed | 0.9 | 3 / 4 of 48 | 4 / 4 of 323 | 0 / 0 of 5 | 0 / 2 of 108 | 23 / 18 of 92 | 22 / 19 of 92 | 0 of 80 | 110 | 43 | 3 | 0 |
| today | openmed | 0.95 | 10 / 8 of 48 | 4 / 4 of 323 | 0 / 0 of 5 | 0 / 2 of 108 | 29 / 29 of 92 | 29 / 27 of 92 | 0 of 80 | 91 | 37 | 1 | 0 |
| today | pii | 0.5 | 19 / 15 of 48 | 4 / 4 of 323 | 0 / 0 of 5 | 0 / 2 of 108 | 49 / 46 of 92 | 49 / 46 of 92 | 0 of 80 | 22 | 0 | 2 | 0 |
| today | pii | 0.7 | 27 / 22 of 48 | 4 / 4 of 323 | 0 / 0 of 5 | 0 / 2 of 108 | 52 / 48 of 92 | 52 / 48 of 92 | 0 of 80 | 8 | 0 | 0 | 0 |
| today | pii | 0.8 | 27 / 22 of 48 | 4 / 4 of 323 | 0 / 0 of 5 | 0 / 2 of 108 | 60 / 53 of 92 | 60 / 53 of 92 | 0 of 80 | 4 | 0 | 0 | 0 |
| today | pii | 0.9 | 27 / 22 of 48 | 4 / 4 of 323 | 0 / 0 of 5 | 0 / 2 of 108 | 60 / 56 of 92 | 60 / 56 of 92 | 0 of 80 | 0 | 0 | 0 | 0 |
| today | pii | 0.95 | 27 / 22 of 48 | 4 / 4 of 323 | 0 / 0 of 5 | 0 / 2 of 108 | 60 / 56 of 92 | 60 / 56 of 92 | 0 of 80 | 0 | 0 | 0 | 0 |

## The second round by language (today's rules)

Streets left / left in part, of the CVs with an address; the last column counts the CVs with a cut that is no address of theirs, no town and no other address.

| Set | Language | CVs | rules alone | openmed 0.9 | openmed 0.8 | pii 0.5 | CVs with a stray cut, openmed 0.9 |
|---|---|---|---|---|---|---|---|
| new | English | 12 | 0 / 0 | 0 / 0 | 0 / 0 | 0 / 0 | 0 |
| new | French | 9 | 9 / 9 | 1 / 0 | 0 / 0 | 9 / 9 | 0 |
| new | German | 13 | 7 / 5 | 5 / 3 | 1 / 1 | 5 / 5 | 0 |
| new | Italian | 10 | 7 / 7 | 2 / 3 | 0 / 1 | 7 / 7 | 1 |
| new | Italian and Portuguese | 17 | 17 / 17 | 6 / 2 | 1 / 1 | 8 / 7 | 0 |
| new | Portuguese | 10 | 10 / 10 | 6 / 7 | 4 / 5 | 10 / 10 | 0 |
| new | Spanish | 9 | 9 / 8 | 2 / 3 | 1 / 3 | 9 / 8 | 0 |
| new | Turkish | 12 | 1 / 0 | 1 / 0 | 0 / 0 | 1 / 0 | 0 |
| new | all | 92 | 60 / 56 | 23 / 18 | 7 / 11 | 49 / 46 | 1 |
| pages | English | 12 | 0 / 0 | 0 / 0 | 0 / 0 | 0 / 0 | 0 |
| pages | French | 9 | 9 / 9 | 2 / 0 | 0 / 0 | 9 / 9 | 0 |
| pages | German | 13 | 7 / 5 | 3 / 3 | 2 / 1 | 5 / 5 | 0 |
| pages | Italian | 10 | 7 / 7 | 2 / 3 | 0 / 1 | 7 / 7 | 1 |
| pages | Italian and Portuguese | 17 | 17 / 17 | 6 / 4 | 1 / 1 | 8 / 7 | 0 |
| pages | Portuguese | 10 | 10 / 10 | 6 / 6 | 4 / 4 | 10 / 10 | 0 |
| pages | Spanish | 9 | 9 / 8 | 2 / 3 | 2 / 2 | 9 / 8 | 0 |
| pages | Turkish | 12 | 1 / 0 | 1 / 0 | 0 / 0 | 1 / 0 | 0 |
| pages | all | 92 | 60 / 56 | 22 / 19 | 9 / 9 | 49 / 46 | 1 |

## Recommendation

Not adopted. Today's rules leave almost no English or Turkish street, and 87 in 100 of the streets of the other languages (second round). openmed at the threshold fixed beforehand (0.9) leaves 32 in 100 of those, at 0.8 10 in 100; it costs 2.7 GB on the GPU, which slows the OCR model 3.3 times, so it would run on the processor (0.5 s a CV). Whether other languages are in scope, and whether to extend the lists or add a model for them, is for a decision; the counts and the conditions are in the module.

## Limits

- The first four sets were seen before and the thresholds are read off them; the second round is new, but 0.8 was looked at afterwards.
- The second round holds 92 CVs, 72 of them written by a local model with simple, often placeholder, addresses and 20 by Gemini in two languages; the cloud model did not answer (429). The sets are kept locally in `data/address-trial/` (git-ignored), so a clone cannot repeat the second round without making them again.
- Made-up text; pages are drawn in one font. The unseen rounds and the models are kept outside the repository: the second round and its pages are not, but the first four sets and the models are.
- The other addresses of the CVs are labelled by their writers, not checked.
- Alone, a model's GPU memory slows the OCR model 3.3 times (measured 2026-12-01 beside it, by hand, not in this report).

| Model | Run on | Seconds a text, all texts | Peak GPU memory, MB | Load, seconds |
|---|---|---|---|---|
| openmed | cuda | 0.37 | 2726 | 6.3 |
| pii | cuda | 0.05 | 1258 | 10.6 |
