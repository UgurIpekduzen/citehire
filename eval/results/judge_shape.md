# The judge on the same content in another shape

`eval/judge_shape.py`, the standard and mixed CVs of the format set. The expectations are in the module and were written before the first run.

| Form | Cells | Changed from the CV as it is | to met | from met | As expected | CVs with a change |
|---|---|---|---|---|---|---|
| as it is | 144 | 0 | 0 | 0 | 142 | 0 |
| again | 144 | 0 | 0 | 0 | 142 | 0 |
| wrapped at 40 | 144 | 1 | 0 | 1 | 141 | 1 |
| wrapped at 70 | 144 | 0 | 0 | 0 | 142 | 0 |
| no empty lines | 144 | 0 | 0 | 0 | 142 | 0 |
| spaced out | 144 | 1 | 0 | 1 | 141 | 1 |
| bold headings | 144 | 0 | 0 | 0 | 142 | 0 |
| title headings | 144 | 0 | 0 | 0 | 142 | 0 |
| other bullets | 144 | 0 | 0 | 0 | 142 | 0 |
| no bullets | 144 | 0 | 0 | 0 | 142 | 0 |
| sections reversed | 144 | 0 | 0 | 0 | 142 | 0 |

## By kind of requirement, all forms together

| Kind | Changes | Cells that changed in any form |
|---|---|---|
| absent | 0 | 0 |
| direct | 0 | 0 |
| education | 2 | 1 |
| synonym | 0 | 0 |
| years | 0 | 0 |

## Cells that changed

- F02-standard cell 2 (education), wrapped at 40: met to unknown (expected met)
- F02-standard cell 2 (education), spaced out: met to partial (expected met)

## Long CVs and requirements of three years

| Form | Cells | Changed | to met | from met | Changes with a refused quote on one side | Met | Met with a quote that does not name the thing |
|---|---|---|---|---|---|---|---|
| as it is | 240 | 0 | 0 | 0 | 0 | 180 | 0 |
| again | 240 | 0 | 0 | 0 | 0 | 180 | 0 |
| wrapped at 40 | 240 | 1 | 0 | 0 | 0 | 180 | 0 |
| no empty lines | 240 | 1 | 0 | 1 | 0 | 179 | 0 |
| sections reversed | 240 | 4 | 0 | 4 | 0 | 176 | 0 |

## With the text put into one shape first

| Set | Judged | Changes between forms | in the wrapped and spaced forms | with sections reversed | As expected (CV as it is) | Moved by the tidying itself |
|---|---|---|---|---|---|---|
| format | as it is | 2 | 2 | 0 | 142/144 | - |
| format | tidied | 1 | 0 | 0 | 142/144 | 0 |
| long | as it is | 6 | 1 | 4 | - | - |
| long | tidied | 8 | 3 | 3 | - | 2 |

## Limits

- Made-up CVs of two shapes; forms that change no word.
- All four runs were made on 2026-11-30 with one code (judgement version 8). One request of the first try of the last run took over 300 seconds and stopped it; the run made again went through.
- No change with the same text again is not a promise: identical requests have given two answers elsewhere.
- The long set has no expected statuses: a change says the two differ, not which is right.
