# OCR: whole jobs left out of a page with a side column

The first table was read before the second reading in halves was added to the application.

`eval/ocr_jobs.py`, first pages of made-up CVs. The expectations are in the module and were written before the first run.

| Duty lines | Layout | Pages | Read by columns | Column read by itself and added | Unanswered | Jobs drawn | Jobs lost (pages) | Of those pages marked | Duty lines lost (pages) | Pages with other years |
|---|---|---|---|---|---|---|---|---|---|---|
| differ | none | 24 | 0 | 0 | 0 | 143 | 0 (0) | 0 | 0 (0) | 0 |
| differ | left | 24 | 0 | 24 | 0 | 143 | 0 (0) | 0 | 0 (0) | 0 |
| differ | right | 24 | 0 | 0 | 0 | 143 | 0 (0) | 0 | 0 (0) | 0 |
| differ | left wide | 24 | 0 | 24 | 0 | 143 | 0 (0) | 0 | 0 (0) | 0 |
| differ | left long | 24 | 0 | 22 | 0 | 143 | 0 (0) | 0 | 0 (0) | 0 |
| differ | right long | 24 | 0 | 0 | 0 | 143 | 0 (0) | 0 | 0 (0) | 0 |
| recur | none | 24 | 0 | 0 | 0 | 143 | 0 (0) | 0 | 0 (0) | 0 |
| recur | left | 24 | 0 | 24 | 0 | 143 | 0 (0) | 0 | 2 (2) | 0 |
| recur | right | 24 | 0 | 0 | 0 | 143 | 1 (1) | 0 | 4 (1) | 1 |
| recur | left wide | 24 | 0 | 23 | 0 | 143 | 0 (0) | 0 | 0 (0) | 0 |
| recur | left long | 24 | 0 | 16 | 0 | 143 | 0 (0) | 0 | 1 (1) | 0 |
| recur | right long | 24 | 0 | 0 | 0 | 143 | 0 (0) | 0 | 2 (1) | 0 |

## Pages that lost a job

- recur-02, right: 1 of 6 jobs, years 13 drawn, 12 read

## With the second reading, on CVs never read before

192 pages, 0 unanswered.

| Way | Jobs lost (pages) | Duty lines lost (pages) | Pages marked | Pages with other years |
|---|---|---|---|---|
| before | 2 (2) | 25 (14) | 0 | 2 |
| now | 0 (0) | 6 (6) | 8 | 0 |

Pages with fewer duty lines now than before: 0. Pages that lost 3 or more before and hold all now: 2 of 2. Newly marked among the 178 that lost no duty line before: 0. Model seconds a page: 9.7 before, 6.6 more now.

## What a lost line did to years and judgements

The 14 pages that lost a duty line before; 10 requirements a page, each held against the drawn page.

| Reading | Cases | Years of a thing changed | Judgement changed | from met |
|---|---|---|---|---|
| before | 140 | 15 | 3 | 2 |
| now | 140 | 7 | 3 | 2 |

## How the second reading and its threshold were chosen

25 pages whose first reading lacked words, 23 that lacked none. 17 of the 25 lacked 2 words or fewer.

| Second reading | Threshold (words) | Lossy pages flagged | Whole pages flagged | Lacked words found | Most beyond on a whole page |
|---|---|---|---|---|---|
| halves | 3 | 8 of 25 | 0 of 23 | 220 of 220 | 0 |
| halves | 5 | 8 of 25 | 0 of 23 | 220 of 220 | 0 |
| halves | 10 | 5 of 25 | 0 of 23 | 220 of 220 | 0 |
| halves | 20 | 4 of 25 | 0 of 23 | 220 of 220 | 0 |
| main | 3 | 8 of 25 | 1 of 23 | 175 of 220 | 7 |
| main | 5 | 8 of 25 | 1 of 23 | 175 of 220 | 7 |
| main | 10 | 5 of 25 | 0 of 23 | 175 of 220 | 7 |
| main | 20 | 4 of 25 | 0 of 23 | 175 of 220 | 7 |

Rows of ink against lines read, flagged at 4 rows short (no model):

| Pages | Lossy pages flagged | Whole pages flagged |
|---|---|---|
| the pages above | 4 of 25 | 0 of 23 |
| stored readings, single | 24 of 43 | 82 of 239 |
| stored readings, double | 40 of 46 | 160 of 219 |

## Limits

- Made-up CVs, one font, a clean render; first pages only.
