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
