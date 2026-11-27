# Identity separation: a held-out set written by another model

`eval/identity_unseen.py`, round 3, set 3340d793dff9, code 8703ecb. Every value is made up. The expectations are in the module and were written before the set.

| What | given | guessed | tagger |
|---|---|---|---|
| cvs | 60 | 60 | 60 |
| name left | 0 | 0 | 0 |
| name left, held back | 0 | 7 | 0 |
| email left | 0 | 0 | 0 |
| phone left | 0 | 1 | 1 |
| dates lost | 0 | 0 | 0 |
| addresses | 47 | 47 | 47 |
| address left | 1 | 1 | 1 |
| others | 110 | 110 | 110 |
| others left | 95 | 95 | 39 |

Values the set did not write as it listed them (not judged): name 0, e-mail 0, phone 0.

## Against the expectations

- given: address left: U058
- guessed: address left: U058
- guessed: phone left: U021

## Limits

- One model wrote the set, from one request; real CVs and a person's would differ.
- Text only: no page goes through the OCR model.
- The judge matches words and digits: a value changed beyond its letters is not seen, and a word that is the name with a case ending is counted.
