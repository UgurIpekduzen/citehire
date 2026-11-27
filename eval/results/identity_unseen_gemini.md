# Identity separation: a held-out set written by another model

`eval/identity_unseen.py`, written by gemini, 20 CVs, set 8c3b569ab35e, code 21e34d3. Every value is made up. The expectations are in the module and were written before the set.

| What | given | guessed | tagger |
|---|---|---|---|
| cvs | 20 | 20 | 20 |
| name left | 0 | 0 | 0 |
| name left, held back | 0 | 0 | 0 |
| email left | 0 | 0 | 0 |
| phone left | 0 | 0 | 0 |
| dates lost | 0 | 0 | 0 |
| addresses | 16 | 16 | 16 |
| address left | 0 | 0 | 0 |
| others | 25 | 25 | 25 |
| others left | 24 | 24 | 16 |

Values the set did not write as it listed them (not judged): name 0, e-mail 0, phone 0.

## Against the expectations

Every expectation held.

## Limits

- One model wrote the set, from one request; real CVs and a person's would differ.
- Text only: no page goes through the OCR model.
- The judge matches words and digits: a value changed beyond its letters is not seen, and a word that is the name with a case ending is counted.
