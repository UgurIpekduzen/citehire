# OCR: the dates beside a job

`eval/ocr_dates.py`, made-up pages read as the application reads them. The expectations and their outcome are in the module. 432 pages, 0 not read.

## The page as drawn, no guide

| Dates | jobs | Pages | Ranges | Lost | Away from the job | Pages with a loss | of those marked | Pages with fewer years | Jobs the count finds, drawn | read |
|---|---|---|---|---|---|---|---|---|---|---|
| left | 1 | 24 | 24 | 7 | 0 | 7 | 0 | 7 | 24 | 14 |
| left | 2 | 24 | 48 | 6 | 0 | 4 | 2 | 4 | 48 | 30 |
| left | 3 | 24 | 72 | 3 | 0 | 1 | 0 | 1 | 72 | 54 |
| left | 5 | 24 | 120 | 0 | 0 | 0 | 0 | 0 | 120 | 80 |
| left | 8 | 24 | 192 | 0 | 0 | 0 | 0 | 0 | 192 | 96 |
| left | 12 | 24 | 288 | 0 | 0 | 0 | 0 | 0 | 288 | 181 |
| right | 1 | 24 | 24 | 1 | 23 | 1 | 0 | 1 | 24 | 0 |
| right | 2 | 24 | 48 | 0 | 40 | 0 | 0 | 6 | 48 | 8 |
| right | 3 | 24 | 72 | 0 | 66 | 0 | 0 | 4 | 72 | 6 |
| right | 5 | 24 | 120 | 0 | 95 | 0 | 0 | 6 | 120 | 25 |
| right | 8 | 24 | 192 | 0 | 160 | 0 | 0 | 5 | 192 | 32 |
| right | 12 | 24 | 288 | 0 | 216 | 0 | 0 | 6 | 288 | 72 |
| inline | 1 | 24 | 24 | 0 | 0 | 0 | 0 | 0 | 24 | 24 |
| inline | 2 | 24 | 48 | 0 | 0 | 0 | 0 | 0 | 48 | 48 |
| inline | 3 | 24 | 72 | 0 | 0 | 0 | 0 | 0 | 72 | 72 |
| inline | 5 | 24 | 120 | 0 | 0 | 0 | 0 | 0 | 120 | 120 |
| inline | 8 | 24 | 192 | 0 | 0 | 0 | 0 | 0 | 192 | 192 |
| inline | 12 | 24 | 288 | 0 | 0 | 0 | 0 | 0 | 288 | 288 |

| Dates | shape | Pages | Ranges | Lost | Away from the job | Pages with a loss | of those marked | Pages with fewer years | Jobs the count finds, drawn | read |
|---|---|---|---|---|---|---|---|---|---|---|
| left | years | 36 | 186 | 7 | 0 | 4 | 0 | 4 | 186 | 54 |
| left | numbers | 36 | 186 | 3 | 0 | 3 | 0 | 3 | 186 | 183 |
| left | names | 36 | 186 | 4 | 0 | 3 | 1 | 3 | 186 | 165 |
| left | present | 36 | 186 | 2 | 0 | 2 | 1 | 2 | 186 | 53 |
| right | years | 36 | 186 | 1 | 122 | 1 | 0 | 1 | 186 | 63 |
| right | numbers | 36 | 186 | 0 | 106 | 0 | 0 | 0 | 186 | 80 |
| right | names | 36 | 186 | 0 | 186 | 0 | 0 | 0 | 186 | 0 |
| right | present | 36 | 186 | 0 | 186 | 0 | 0 | 27 | 186 | 0 |
| inline | years | 36 | 186 | 0 | 0 | 0 | 0 | 0 | 186 | 186 |
| inline | numbers | 36 | 186 | 0 | 0 | 0 | 0 | 0 | 186 | 186 |
| inline | names | 36 | 186 | 0 | 0 | 0 | 0 | 0 | 186 | 186 |
| inline | present | 36 | 186 | 0 | 0 | 0 | 0 | 0 | 186 | 186 |

| Dates | heading | Pages | Ranges | Lost | Away from the job | Pages with a loss | of those marked | Pages with fewer years | Jobs the count finds, drawn | read |
|---|---|---|---|---|---|---|---|---|---|---|
| left | False | 72 | 372 | 16 | 0 | 12 | 2 | 12 | 372 | 257 |
| left | True | 72 | 372 | 0 | 0 | 0 | 0 | 0 | 372 | 198 |
| right | False | 72 | 372 | 1 | 235 | 1 | 0 | 16 | 372 | 136 |
| right | True | 72 | 372 | 0 | 365 | 0 | 0 | 12 | 372 | 7 |
| inline | False | 72 | 372 | 0 | 0 | 0 | 0 | 0 | 372 | 372 |
| inline | True | 72 | 372 | 0 | 0 | 0 | 0 | 0 | 372 | 372 |

Years counted for a job's own role (`experience.years_for`):

| Dates | Jobs | As drawn | Unknown | Fewer | More |
|---|---|---|---|---|---|
| left | 744 | 728 | 14 | 2 | 0 |
| right | 744 | 166 | 578 | 0 | 0 |
| inline | 744 | 744 | 0 | 0 | 0 |

## With the guide (as the application reads)

| Dates | jobs | Pages | Ranges | Lost | Away from the job | Pages with a loss | of those marked | Pages with fewer years | Jobs the count finds, drawn | read |
|---|---|---|---|---|---|---|---|---|---|---|
| left | 1 | 24 | 24 | 0 | 0 | 0 | 0 | 0 | 24 | 21 |
| left | 2 | 24 | 48 | 0 | 0 | 0 | 0 | 0 | 48 | 36 |
| left | 3 | 24 | 72 | 0 | 0 | 0 | 0 | 0 | 72 | 57 |
| left | 5 | 24 | 120 | 0 | 0 | 0 | 0 | 0 | 120 | 80 |
| left | 8 | 24 | 192 | 0 | 0 | 0 | 0 | 0 | 192 | 96 |
| left | 12 | 24 | 288 | 0 | 0 | 0 | 0 | 0 | 288 | 181 |
| right | 1 | 24 | 24 | 0 | 0 | 0 | 0 | 0 | 24 | 24 |
| right | 2 | 24 | 48 | 0 | 0 | 0 | 0 | 0 | 48 | 48 |
| right | 3 | 24 | 72 | 0 | 0 | 0 | 0 | 0 | 72 | 72 |
| right | 5 | 24 | 120 | 0 | 0 | 0 | 0 | 0 | 120 | 120 |
| right | 8 | 24 | 192 | 0 | 0 | 0 | 0 | 0 | 192 | 192 |
| right | 12 | 24 | 288 | 0 | 0 | 0 | 0 | 0 | 288 | 288 |
| inline | 1 | 24 | 24 | 0 | 0 | 0 | 0 | 0 | 24 | 24 |
| inline | 2 | 24 | 48 | 0 | 0 | 0 | 0 | 0 | 48 | 48 |
| inline | 3 | 24 | 72 | 0 | 0 | 0 | 0 | 0 | 72 | 72 |
| inline | 5 | 24 | 120 | 0 | 0 | 0 | 0 | 0 | 120 | 120 |
| inline | 8 | 24 | 192 | 0 | 0 | 0 | 0 | 0 | 192 | 192 |
| inline | 12 | 24 | 288 | 0 | 0 | 0 | 0 | 0 | 288 | 288 |

| Dates | shape | Pages | Ranges | Lost | Away from the job | Pages with a loss | of those marked | Pages with fewer years | Jobs the count finds, drawn | read |
|---|---|---|---|---|---|---|---|---|---|---|
| left | years | 36 | 186 | 0 | 0 | 0 | 0 | 0 | 186 | 61 |
| left | numbers | 36 | 186 | 0 | 0 | 0 | 0 | 0 | 186 | 186 |
| left | names | 36 | 186 | 0 | 0 | 0 | 0 | 0 | 186 | 169 |
| left | present | 36 | 186 | 0 | 0 | 0 | 0 | 0 | 186 | 55 |
| right | years | 36 | 186 | 0 | 0 | 0 | 0 | 0 | 186 | 186 |
| right | numbers | 36 | 186 | 0 | 0 | 0 | 0 | 0 | 186 | 186 |
| right | names | 36 | 186 | 0 | 0 | 0 | 0 | 0 | 186 | 186 |
| right | present | 36 | 186 | 0 | 0 | 0 | 0 | 0 | 186 | 186 |
| inline | years | 36 | 186 | 0 | 0 | 0 | 0 | 0 | 186 | 186 |
| inline | numbers | 36 | 186 | 0 | 0 | 0 | 0 | 0 | 186 | 186 |
| inline | names | 36 | 186 | 0 | 0 | 0 | 0 | 0 | 186 | 186 |
| inline | present | 36 | 186 | 0 | 0 | 0 | 0 | 0 | 186 | 186 |

| Dates | heading | Pages | Ranges | Lost | Away from the job | Pages with a loss | of those marked | Pages with fewer years | Jobs the count finds, drawn | read |
|---|---|---|---|---|---|---|---|---|---|---|
| left | False | 72 | 372 | 0 | 0 | 0 | 0 | 0 | 372 | 273 |
| left | True | 72 | 372 | 0 | 0 | 0 | 0 | 0 | 372 | 198 |
| right | False | 72 | 372 | 0 | 0 | 0 | 0 | 0 | 372 | 372 |
| right | True | 72 | 372 | 0 | 0 | 0 | 0 | 0 | 372 | 372 |
| inline | False | 72 | 372 | 0 | 0 | 0 | 0 | 0 | 372 | 372 |
| inline | True | 72 | 372 | 0 | 0 | 0 | 0 | 0 | 372 | 372 |

Years counted for a job's own role (`experience.years_for`):

| Dates | Jobs | As drawn | Unknown | Fewer | More |
|---|---|---|---|---|---|
| left | 744 | 744 | 0 | 0 | 0 |
| right | 744 | 744 | 0 | 0 | 0 |
| inline | 744 | 744 | 0 | 0 | 0 |

## Pages the joining rule was not shaped on

As drawn, then with the guide.

| Kind | Pages | Ranges | With their job | Header values found | Table rows given a range |
|---|---|---|---|---|---|
| left | 6 | 18 | 18 to 18 | 14 to 14 | 0 |
| right | 6 | 18 | 8 to 18 | 18 to 18 | 0 |
| city | 6 | 18 | 17 to 17 | 18 to 18 | 0 |
| table | 6 | 18 | 18 to 18 | 17 to 17 | 0 |

## Headers not drawn before

As drawn, then with the guide.

| Header | Pages | Values found | Found as drawn, not with the guide | Newly left in the content | Left with the three typed | Guessed to uncertain | Ranges | With their job |
|---|---|---|---|---|---|---|---|---|
| centred | 8 | 6 to 6 | 0 | 0 | 0 | 0 | 24 | 12 to 24 |
| two rows | 8 | 16 to 16 | 0 | 0 | 0 | 0 | 24 | 12 to 24 |
| apart | 8 | 12 to 12 | 0 | 0 | 0 | 0 | 24 | 8 to 20 |
| large name | 8 | 19 to 19 | 0 | 0 | 0 | 0 | 24 | 4 to 8 |
| form | 8 | 16 to 16 | 0 | 0 | 0 | 0 | 24 | 0 to 12 |

## Other layouts: the pages with a joined copy

| Layout | Pages | Ranges moved or added | Part twice | Pages losing a duty line | with a duty line added | with fewer words | with words in worse order |
|---|---|---|---|---|---|---|---|
| single | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| dated | 58 | 237 | 0 | 0 | 0 | 0 | 0 |
| timeline | 30 | 2 | 0 | 0 | 0 | 0 | 0 |
| labels | 30 | 0 | 0 | 0 | 0 | 0 | 0 |
| double | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| headed | 1 | 0 | 0 | 0 | 0 | 0 | 0 |
| sidebar | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| three | 1 | 0 | 0 | 0 | 0 | 0 | 0 |

## Pages of the skip study with a joined copy

| Pages | Ranges moved or added | Pages missing more drawn lines with the guide |
|---|---|---|
| 50 | 0 | 0 |

## What the guide changed besides dates

| Set | Pages | Not read | With a guide | Ranges moved or added | Pages with another word | Ranges taken from their job | Seconds of the page, of its guide (guided pages) |
|---|---|---|---|---|---|---|---|
| study | 432 | 0 | 288 | 617 | 0 | 0 | 9.0, 3.8 |
| not shaped on | 24 | 0 | 12 | 12 | 0 | 0 | 8.4, 3.7 |
| headers | 40 | 0 | 32 | 52 | 0 | 0 | 9.3, 3.5 |
| other layouts | 120 | 0 | 120 | 239 | 0 | 0 | 13.3, 5.1 |
| skip study | 50 | 0 | 50 | 0 | 0 | 0 | 8.3, 5.3 |

## A change tried and not added

Closing the blank between a date and its line before the page is read, and reading that page in place of the one drawn, brought every date to its job on the pages it was shaped on. On pages with a header it was not shaped on, 7 identity values were no longer found, 3 names became uncertain and 3 pages held fewer words, though the header itself was not touched (2026-12-01). The joined copy is now read only as a guide to where the dates go.

## Limits

- Made-up pages, a clean render; each job of the study pages has one duty line, the unseen and header pages two.
- A date under a title, a ruled or shaded column and a real scan were not tried.
- Each page with parted rows costs one more reading, also when nothing moves.
- A range is not put on a line that starts with a small letter or a bullet; a job's title that does is left without its range.
