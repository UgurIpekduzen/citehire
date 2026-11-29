# OCR: can a part written twice be noticed

`eval/ocr_detect.py`, 547 whole readings of made-up CVs. The ways, their values and the expectations are in the module and were written before the first count.

| Way | Pages judged | With a part twice | Caught | Without | Flagged wrongly |
|---|---|---|---|---|---|
| A: a run of 12 words twice in the text | 547 | 22 | 22 | 525 | 89 |
| B: 1.2 times the characters the ink has room for | 547 | 22 | 7 | 525 | 1 |
| C: more words than a second reading in halves | 265 | 22 | 22 | 243 | 3 |
| A and C: suspected by A, confirmed by C | 265 | 22 | 22 | 243 | 3 |

## Limits

- Made-up CVs, one font, a clean render; the pages with a part twice are few and alike.
- C was measured on pages of two columns only and costs two reads a page.
