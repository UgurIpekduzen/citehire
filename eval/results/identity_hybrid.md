# Identity separation: rules, the tagger and pages read by OCR

`eval/identity_hybrid.py`. Every value is made up. The tagger is cut at 0.9, as the application does.

## Development cases (written before any output)

| Family | Cases | Left after the rules | Left after rules and tagger | Still left with the tagger |
|---|---|---|---|---|
| header | 10 | 2 | 0 | none |
| others | 3 | 1 | 0 | none |
| turkish | 6 | 0 | 0 | none |
| contact | 7 | 5 | 5 | C02, C03, C04, C05, C07 |
| age | 2 | 2 | 2 | A01, A02 |
| hidden | 3 | 3 | 3 | Z01, Z02, Z03 |
| disguised | 4 | 3 | 2 | D02, D03 |
| long | 3 | 3 | 0 | none |

## The earlier sets

| Group | Texts | Left after the rules | Left after rules and tagger |
|---|---|---|---|
| fuzz/in | 57 | 0 | 0 |
| fuzz/out | 19 | 18 | 11 |
| name/Last, First | 48 | 48 | 48 |
| name/a birth date | 48 | 36 | 12 |
| name/a mentor | 48 | 42 | 0 |
| name/a name in a sentence | 48 | 48 | 1 |
| name/a signature line | 48 | 48 | 0 |
| name/a street address | 48 | 30 | 30 |
| name/lower case | 48 | 48 | 17 |

Texts with no identity once the rules ran (any cut is an alarm), CVs with a cut and what it took:

| Texts | CVs | CVs with a cut | years | school or company | town on the contact line | other |
|---|---|---|---|---|---|---|
| demo | 16 | 0 | 0 | 0 | 0 | 0 |
| format set | 64 | 18 | 0 | 0 | 13 | 5 |
| kaggle | 150 | 0 | 0 | 0 | 0 | 0 |

Tagger: 0.028 s a text.

## Pages read by the OCR model

Pages: 89, read: 89, with markdown or HTML marks in the text: 0 (none).

| Family | Pages with a value to remove | Value read letter for letter | Left after the rules | Left after rules and tagger |
|---|---|---|---|---|
| header | 7 | 7 | 2 | 0 |
| others | 3 | 3 | 1 | 0 |
| turkish | 6 | 6 | 0 | 0 |
| contact | 7 | 7 | 4 | 4 |
| age | 2 | 2 | 2 | 2 |
| demo | 32 | 32 | 0 | 0 |

## Limits

- A development set: a fix may look at these cases, so a later count over them is not evidence for a case not seen.
- Made-up CVs on plain pages in one font; the OCR counts leave out values the model misread.
- The format set's standard texts hold no identity, so among whole CVs only the demo CVs test whether identity values survive.
- The pages of the hidden-character and markup cases are not drawn.
- One machine, one run.
