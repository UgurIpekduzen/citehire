# Identity separation: the held-out set

`eval/identity_holdout.py`, written after the last change and run once. Every value is made up.

## Values that must be gone

| Source | Family | Cases | Left after the rules | Left after rules and tagger |
|---|---|---|---|---|
| text | header | 8 | 1 (h3) | 0 (none) |
| text | references | 5 | 0 (none) | 0 (none) |
| text | address | 5 | 0 (none) | 0 (none) |
| text | birth | 3 | 1 (b1) | 0 (none) |
| text | name forms | 5 | 3 (n1, n2, n4) | 3 (n1, n2, n4) |
| ocr | header | 6 | 1 (h3) | 0 (none) |
| ocr | references | 4 | 0 (none) | 0 (none) |
| ocr | address | 3 | 0 (none) | 0 (none) |
| ocr | birth | 0 | 0 (none) | 0 (none) |
| ocr | name forms | 3 | 3 (n1, n3, n5) | 2 (n1, n3) |

## Lines that must stay (text, not pages)

| Path | Lines | Lost | Which |
|---|---|---|---|
| rules | 32 | 0 | none |
| hybrid | 32 | 0 | none |

## Does the tagger's cut move a judgement?

Format set CVs whose content the tagger changes: 18. Cells: 80; as expected after the rules 79, after rules and tagger 79; cells that differ between the two 0; CVs whose counted years differ 0.

## Findings

- Rules, one leak of a form the rules claim to cut: a space before the colon after "Doğ. Tar" (b1). The tagger cut it.
- Rules and tagger, limits already written: a name of three letters typed plain or with an ending (n1, n2, n4) and a title no list knows above the name with no e-mail (h3, which the tagger cut).
- The OCR model left out the name line of many pages; where it did, the name is not known and its later mentions stay (n3, n5 as pages). This is a loss of text before any separation, seen on short made-up pages.
- Of 34 pages with the same two header lines, the OCR text of 15 did not hold the name.

## Recommendation on the tagger

Keep the tagger off by default and switch it on where real CVs are kept. For it: it cut the references, the sentences with names and both rule leaks above, moved no judgement (80 cells) and costs 0.03 s a CV. Against making it the default: it needs about 6 GB of installation and a server of its own, a CV is refused when that server is down, and it cuts the town on the contact line and some firm names. The choice is the user's.

## Limits

- One author wrote the rules and this set and knows what the rules look for: the counts are kinder than a stranger's set would be.
- Small: a handful of cases a family; made-up values, one font, plain pages, one run.
- The judgement is judged once a side, and the model does not repeat exactly: a differing cell is not proof of a cut's effect.
