# Identity separation: rules that must hold over made-up CVs

`eval/identity_invariants.py`, 6000 CVs from seed 20261127. Expectations were written before the first run.

## Identity given with the CV

| What | Count | Expected |
|---|---|---|
| name left | 0 | 0 |
| email left | 0 | 0 |
| phone left | 0 | 0 |
| years changed | 0 | 0 |
| skills line lost | 0 | 0 |

## Identity guessed

Status: guessed 3816, uncertain 2184 (held back from the model). E-mail left 0, phone left 0, years changed 0, skills line lost 0.

| Path | Name left, uncertain | Name left, guessed (silent) | Referees | Referee left |
|---|---|---|---|---|
| rules | 1297 | 2 | 2383 | 7 |
| tagger | 635 | 0 | 2383 | 6 |

With the tagger: years changed 0, skills line lost 0.

## Silent leaks by what stood above the name

| What stood above the name | CVs | rules | tagger |
|---|---|---|---|
| name first | 880 | 0 | 0 |
| a town above | 861 | 0 | 0 |
| a slogan above | 844 | 1 | 0 |
| a known title above | 860 | 0 | 0 |
| an unknown title above | 861 | 1 | 0 |
| markdown | 851 | 0 | 0 |
| name last of the head | 843 | 0 | 0 |

## Silent leaks by the e-mail

| The e-mail | CVs | rules | tagger |
|---|---|---|---|
| first.last | 1497 | 0 | 0 |
| initial and last | 1452 | 0 | 0 |
| a nickname | 1546 | 0 | 0 |
| none | 1505 | 2 | 0 |

## Limits

- The parts are written by the author of the rules: a layout or a wording no part has is not tried. No page goes through the OCR model.
- A referee who shares a word with the candidate's name is not counted.
