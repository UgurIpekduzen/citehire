# OCR: parts of a page written twice

`eval/ocr_repeat.py`, 415 pages of made-up CVs drawn as images. The expectations are in the module and were written before the first page was read. A page counts when 10 of its words or more stand in the text beyond their count on the page.

| Set | Layout | Pages | With a part twice | Words on them (median) | Words on the others (median) |
|---|---|---|---|---|---|
| one page | single | 127 | 0 | - | 117 |
| one page | double | 127 | 0 | - | 117 |
| long | single | 95 | 0 | - | 163 |
| long | double | 66 | 5 | 294 | 239 |

Pages not read: 0. Pages read in halves: 4, of which with a part twice: 0.

## Trials: what sets it off

A page with no answer whole is read in halves.

| Documents | Pages | No answer whole | Answered whole with a part twice | Most words written again |
|---|---|---|---|---|
| four people, clean layout | 10 | 0 | 0 | 1 |
| four people, broken layout | 8 | 2 | 0 | 0 |
| each CV twice in a row | 10 | 5 | 3 | 97 |
| one person, duty lines differ | 58 | 0 | 0 | 2 |
| one person, duty lines recur | 59 | 2 | 14 | 59 |

## The pages with a part twice

| Page | Words on the page | Words read | Written again | Not on the page |
|---|---|---|---|---|
| long-05 double 2 | 294 | 457 | 163 | 0 |
| long-07 double 2 | 298 | 348 | 55 | 1 |
| long-08 double 2 | 258 | 287 | 31 | 0 |
| long-02 double 2 | 139 | 152 | 13 | 0 |
| long-07 double 1 | 304 | 274 | 11 | 0 |

## Limits

- Made-up CVs, one font, a clean render: a real scan differs.
- A word read as another word of the page counts as written again.
