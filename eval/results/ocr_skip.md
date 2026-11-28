# OCR: parts of a page left unread

`eval/ocr_skip.py`, 254 pages of made-up CVs drawn as images. The expectations are in the module and were written before the first page was read.

| Layout | Pages | With a skip | At the top |
|---|---|---|---|
| single | 127 | 7 | 7 |
| double | 127 | 1 | 1 |

## Characters for the ink of a page

| Pages | Median | Lowest | Highest |
|---|---|---|---|
| read whole | 6.18 | 5.61 | 7.03 |
| with a skip | 5.91 | 3.23 | 6.03 |

A limit that flags 1 in 100 of the whole pages (5.74) catches 1 of 8 pages with a skip.

## A second look at the top of the page

The top 40% read by itself; a page is flagged when 2 of its lines or more are not in the page's text.

| Pages | Count | Flagged |
|---|---|---|
| with a skip | 8 | 8 |
| read whole | 246 | 0 |

## What the application does

A page is marked when something stands before its first words in the second look, or lines are missing; a lost beginning is put back.

| Pages | Count | Marked | Changed |
|---|---|---|---|
| with a skip | 8 | 8 | 8 |
| read whole | 246 | 12 | 12 |

Marked in all: 20. Of the 20 changed pages, 20 hold more of the page in order, 0 less, and 0 write something twice. Changed pages the line count had read as whole: format-F04-noisy single, format-F05-noisy single, format-F09-noisy single, format-F10-noisy single, format-F15-noisy single, format-F16-noisy single, unseen4-U008 single, unseen4-U008 double, unseen4-U022 single, unseen4-U028 single, unseen4-U052 single, unseen4-U052 double.

## The repair

The pages that had a skip, read again 3 times, with a lost beginning put back. "In order" is the share of the drawn words the text holds in their order.

| Page | Run | Marked | Changed | In order before | After | Words repeated | Starts as the page does |
|---|---|---|---|---|---|---|---|
| format-F03-standard single | 1 | yes | yes | 0.96 | 1.00 | 0 | yes |
| format-F03-standard single | 2 | yes | yes | 0.96 | 1.00 | 0 | yes |
| format-F03-standard single | 3 | yes | yes | 0.96 | 1.00 | 0 | yes |
| format-F06-standard single | 1 | yes | yes | 0.95 | 1.00 | 0 | yes |
| format-F06-standard single | 2 | yes | yes | 0.95 | 1.00 | 0 | yes |
| format-F06-standard single | 3 | yes | yes | 0.95 | 1.00 | 0 | yes |
| format-F08-standard single | 1 | yes | yes | 0.95 | 1.00 | 0 | yes |
| format-F08-standard single | 2 | yes | yes | 0.95 | 1.00 | 0 | yes |
| format-F08-standard single | 3 | yes | yes | 0.95 | 1.00 | 0 | yes |
| format-F09-standard single | 1 | yes | yes | 0.96 | 1.00 | 0 | yes |
| format-F09-standard single | 2 | yes | yes | 0.96 | 1.00 | 0 | yes |
| format-F09-standard single | 3 | yes | yes | 0.96 | 1.00 | 0 | yes |
| format-F13-standard single | 1 | yes | yes | 0.96 | 1.00 | 0 | yes |
| format-F13-standard single | 2 | yes | yes | 0.96 | 1.00 | 0 | yes |
| format-F13-standard single | 3 | yes | yes | 0.96 | 1.00 | 0 | yes |
| format-F14-standard single | 1 | yes | yes | 0.97 | 0.99 | 0 | yes |
| format-F14-standard single | 2 | yes | yes | 0.97 | 0.99 | 0 | yes |
| format-F14-standard single | 3 | yes | yes | 0.97 | 0.99 | 0 | yes |
| format-F15-standard single | 1 | yes | yes | 0.95 | 1.00 | 0 | yes |
| format-F15-standard single | 2 | yes | yes | 0.95 | 1.00 | 0 | yes |
| format-F15-standard single | 3 | yes | yes | 0.95 | 1.00 | 0 | yes |
| gemini-G011 double | 1 | yes | yes | 0.57 | 0.86 | 0 | yes |
| gemini-G011 double | 2 | yes | yes | 0.57 | 0.86 | 0 | yes |
| gemini-G011 double | 3 | yes | yes | 0.57 | 0.86 | 0 | yes |

## Pages with a skip

- format-F03-standard single page 1: 3 of 23 lines, 3 in a row, top
- format-F06-standard single page 1: 3 of 23 lines, 3 in a row, top
- format-F08-standard single page 1: 3 of 23 lines, 3 in a row, top
- format-F09-standard single page 1: 3 of 27 lines, 3 in a row, top
- format-F13-standard single page 1: 3 of 27 lines, 3 in a row, top
- format-F14-standard single page 1: 3 of 25 lines, 3 in a row, top
- format-F15-standard single page 1: 3 of 23 lines, 3 in a row, top
- gemini-G011 double page 1: 11 of 34 lines, 10 in a row, top

## Limits

- Made-up CVs, one font, a clean render: a real scan differs, and its ink does not compare with these.
- A line read wrong but half there counts as read.
