# Identity separation: the first held-out set, run again

`eval/identity_holdout.py --again`. The rules have changed since this set was first run (`identity_holdout.md`), some of them because of it, so these counts are not evidence for a case not seen. Every value is made up.

## Values that must be gone

| Source | Family | Cases | Left after the rules | Left after rules and tagger |
|---|---|---|---|---|
| text | header | 8 | 1 (h3) | 0 (none) |
| text | references | 5 | 0 (none) | 0 (none) |
| text | address | 5 | 0 (none) | 0 (none) |
| text | birth | 3 | 0 (none) | 0 (none) |
| text | name forms | 5 | 3 (n1, n2, n4) | 3 (n1, n2, n4) |
| ocr | header | 7 | 1 (h3) | 0 (none) |
| ocr | references | 5 | 0 (none) | 0 (none) |
| ocr | address | 5 | 0 (none) | 0 (none) |
| ocr | birth | 3 | 0 (none) | 0 (none) |
| ocr | name forms | 5 | 3 (n1, n2, n4) | 3 (n1, n2, n4) |

## Lines that must stay (text, not pages)

| Path | Lines | Lost | Which |
|---|---|---|---|
| rules | 32 | 0 | none |
| hybrid | 32 | 0 | none |

## Does the tagger's cut move a judgement?

Format set CVs whose content the tagger changes: 18. Cells: 80; as expected after the rules 79, after rules and tagger 79; cells that differ between the two 0; CVs whose counted years differ 0.

## Pages

Of 34 pages with the same two header lines, the OCR text of 0 did not hold the name.

## Limits

- One author wrote the rules and this set and knows what the rules look for: the counts are kinder than a stranger's set would be.
- Small: a handful of cases a family; made-up values, one font, plain pages, one run.
- The judgement is judged once a side, and the model does not repeat exactly: a differing cell is not proof of a cut's effect.
