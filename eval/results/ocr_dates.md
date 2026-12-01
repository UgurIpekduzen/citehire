# OCR: the dates beside a job

`eval/ocr_dates.py`, made-up pages read as the application reads them. The expectations and their outcome are in the module. 432 pages, 0 not read.

| Dates | jobs | Pages | Ranges | Lost | Away from the job | Pages with a loss | of those marked | Pages with fewer years | Jobs the count finds, drawn | read |
|---|---|---|---|---|---|---|---|---|---|---|
| left | 1 | 24 | 24 | 7 | 0 | 7 | 0 | 7 | 24 | 13 |
| left | 2 | 24 | 48 | 6 | 0 | 4 | 2 | 4 | 48 | 30 |
| left | 3 | 24 | 72 | 3 | 0 | 1 | 0 | 1 | 72 | 54 |
| left | 5 | 24 | 120 | 0 | 0 | 0 | 0 | 0 | 120 | 80 |
| left | 8 | 24 | 192 | 0 | 0 | 0 | 0 | 0 | 192 | 96 |
| left | 12 | 24 | 288 | 0 | 0 | 0 | 0 | 0 | 288 | 169 |
| right | 1 | 24 | 24 | 1 | 23 | 1 | 0 | 1 | 24 | 0 |
| right | 2 | 24 | 48 | 0 | 40 | 0 | 0 | 6 | 48 | 8 |
| right | 3 | 24 | 72 | 0 | 66 | 0 | 0 | 4 | 72 | 6 |
| right | 5 | 24 | 120 | 0 | 95 | 0 | 0 | 6 | 120 | 25 |
| right | 8 | 24 | 192 | 0 | 160 | 0 | 0 | 5 | 192 | 32 |
| right | 12 | 24 | 288 | 0 | 216 | 0 | 0 | 6 | 288 | 72 |
| inline | 1 | 24 | 24 | 0 | 0 | 0 | 0 | 0 | 24 | 22 |
| inline | 2 | 24 | 48 | 0 | 0 | 0 | 0 | 0 | 48 | 46 |
| inline | 3 | 24 | 72 | 0 | 0 | 0 | 0 | 0 | 72 | 69 |
| inline | 5 | 24 | 120 | 0 | 0 | 0 | 0 | 0 | 120 | 120 |
| inline | 8 | 24 | 192 | 0 | 0 | 0 | 0 | 0 | 192 | 192 |
| inline | 12 | 24 | 288 | 0 | 0 | 0 | 0 | 0 | 288 | 288 |

| Dates | shape | Pages | Ranges | Lost | Away from the job | Pages with a loss | of those marked | Pages with fewer years | Jobs the count finds, drawn | read |
|---|---|---|---|---|---|---|---|---|---|---|
| left | years | 36 | 186 | 7 | 0 | 4 | 0 | 4 | 186 | 54 |
| left | numbers | 36 | 186 | 3 | 0 | 3 | 0 | 3 | 186 | 183 |
| left | names | 36 | 186 | 4 | 0 | 3 | 1 | 3 | 186 | 152 |
| left | present | 36 | 186 | 2 | 0 | 2 | 1 | 2 | 186 | 53 |
| right | years | 36 | 186 | 1 | 122 | 1 | 0 | 1 | 186 | 63 |
| right | numbers | 36 | 186 | 0 | 106 | 0 | 0 | 0 | 186 | 80 |
| right | names | 36 | 186 | 0 | 186 | 0 | 0 | 0 | 186 | 0 |
| right | present | 36 | 186 | 0 | 186 | 0 | 0 | 27 | 186 | 0 |
| inline | years | 36 | 186 | 0 | 0 | 0 | 0 | 0 | 186 | 186 |
| inline | numbers | 36 | 186 | 0 | 0 | 0 | 0 | 0 | 186 | 186 |
| inline | names | 36 | 186 | 0 | 0 | 0 | 0 | 0 | 186 | 179 |
| inline | present | 36 | 186 | 0 | 0 | 0 | 0 | 0 | 186 | 186 |

| Dates | heading | Pages | Ranges | Lost | Away from the job | Pages with a loss | of those marked | Pages with fewer years | Jobs the count finds, drawn | read |
|---|---|---|---|---|---|---|---|---|---|---|
| left | False | 72 | 372 | 16 | 0 | 12 | 2 | 12 | 372 | 256 |
| left | True | 72 | 372 | 0 | 0 | 0 | 0 | 0 | 372 | 186 |
| right | False | 72 | 372 | 1 | 235 | 1 | 0 | 16 | 372 | 136 |
| right | True | 72 | 372 | 0 | 365 | 0 | 0 | 12 | 372 | 7 |
| inline | False | 72 | 372 | 0 | 0 | 0 | 0 | 0 | 372 | 371 |
| inline | True | 72 | 372 | 0 | 0 | 0 | 0 | 0 | 372 | 366 |

Years counted for a job's own role (`experience.years_for`):

| Dates | Jobs | As drawn | Unknown | Fewer | More |
|---|---|---|---|---|---|
| left | 744 | 716 | 26 | 2 | 0 |
| right | 744 | 166 | 578 | 0 | 0 |
| inline | 744 | 739 | 5 | 0 | 0 |

## A change tried and not added

Closing the blank between a date and its line before the page is read brought every date to its job on the pages it was shaped on. On pages with a header it was not shaped on, 7 identity values were no longer found, 3 names became uncertain and 3 pages held fewer words, though the header itself was not touched. The application reads pages as drawn; the figures of the trial are in the module.

## Limits

- Dates at the right edge or in a column of their own are parted from their jobs, and the page is mostly not marked.
- Made-up pages, one font, a clean render; each job has one duty line here (right edge dates were seen parted with long and several duty lines too, in a smaller trial that is not kept).
- A date under a title, a ruled or shaded column and a real scan were not tried.
