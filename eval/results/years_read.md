# Years of a read or wrapped CV against the typed one

`eval/years_read.py`, the standard and noisy CVs of the format set. No model. The expectations are in the module.

| Source | Counts | Differ before the change | Differ now | Higher | Lower or unknown |
|---|---|---|---|---|---|
| wrapped at 78 | 64 | 2 | 0 | 0 | 0 |
| wrapped at 40 | 64 | 7 | 3 | 0 | 3 |
| read from PDF | 128 | 11 | 3 | 0 | 3 |

## Counts that differ now

- wrapped at 40, F02 noisy, SQL: typed 6.0, counted 2.0
- wrapped at 40, F14 standard, .NET: typed 21.0, counted 11.0
- wrapped at 40, F14 noisy, .NET: typed 21.0, counted None
- read from PDF, F02 noisy double, SQL: typed 6.0, counted 2.0
- read from PDF, F14 standard double, .NET: typed 21.0, counted 11.0
- read from PDF, F14 noisy double, .NET: typed 21.0, counted None

## Limits

- Made-up CVs drawn in one font on plain pages; the kept PDF texts are of one reading by the OCR model.
- The noisy shape is two columns typed on shared lines; drawn, it is wrapped as running text, which no real two column page is.
- The typed count is the reference, not a judgement of what is right.
