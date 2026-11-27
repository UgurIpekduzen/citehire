# Identity separation: a held-out set written by another model

`eval/identity_unseen.py`, round 2, set fb893f90e7ee, code cae4796. Every value is made up. The expectations are in the module and were written before the set.

| What | given | guessed | tagger |
|---|---|---|---|
| cvs | 60 | 60 | 60 |
| name left | 2 | 2 | 2 |
| name left, held back | 0 | 12 | 1 |
| email left | 0 | 0 | 0 |
| phone left | 0 | 1 | 1 |
| dates lost | 0 | 0 | 0 |
| addresses | 46 | 46 | 46 |
| address left | 2 | 2 | 2 |
| others | 105 | 105 | 105 |
| others left | 88 | 88 | 30 |

Values the set did not write as it listed them (not judged): name 0, e-mail 0, phone 0.

## Against the expectations

- given: address left: U003, U058
- given: name left: U006, U010
- guessed: address left: U003, U058
- guessed: phone left: U048

## Limits

- One model wrote the set, from one request; real CVs and a person's would differ.
- Text only: no page goes through the OCR model.
- The judge matches words and digits: a value changed beyond its letters is not seen, and a word that starts like the name is counted.
