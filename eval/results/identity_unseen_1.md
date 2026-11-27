# Identity separation: a held-out set written by another model

`eval/identity_unseen.py`, round 1, set 7bd42c0823b8, code 5abab82. Every value is made up. The expectations are in the module and were written before the set.

| What | given | guessed | tagger |
|---|---|---|---|
| cvs | 60 | 60 | 60 |
| name left | 1 | 3 | 3 |
| name left, held back | 0 | 12 | 0 |
| email left | 0 | 0 | 0 |
| phone left | 0 | 0 | 0 |
| dates lost | 0 | 0 | 0 |
| addresses | 47 | 47 | 47 |
| address left | 14 | 14 | 13 |
| others | 93 | 93 | 93 |
| others left | 77 | 77 | 18 |

Values the set did not write as it listed them (not judged): name 0, e-mail 0, phone 0.

## Against the expectations

- given: name left: U022

## Limits

- One model wrote the set, from one request; real CVs and a person's would differ.
- Text only: no page goes through the OCR model.
- The judge matches words and digits: a value changed beyond its letters is not seen, and a word that starts like the name is counted.
