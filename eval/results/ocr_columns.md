# OCR: the two columns of a page read apart

`eval/ocr_columns.py`, made-up CVs. The expectations are in the module and were written before the first run.

## Where columns are found

| Layout | Pages with two columns | Found | Pages with one column | Found | Narrow column read by itself |
|---|---|---|---|---|---|
| single | 0 | 0 | 281 | 0 | 0 |
| dated | 0 | 0 | 60 | 0 | 0 |
| timeline | 0 | 0 | 30 | 0 | 24 |
| labels | 0 | 0 | 30 | 0 | 24 |
| double | 250 | 239 | 0 | 0 | 0 |
| headed | 60 | 57 | 0 | 0 | 0 |
| sidebar | 24 | 0 | 36 | 0 | 24 |

## Read whole and by columns

Pages where columns were found when this was run; the others are read whole either way. Since the quarter rule the application reads a sidebar page whole: the table is why that loses nothing.

| Layout | Way | Pages | No answer | With a part twice | Duty lines added (pages) | Duty lines lost (pages) | Words held, lowest | Words in order, lowest |
|---|---|---|---|---|---|---|---|---|
| headed | whole | 28 | 1 | 11 | 67 (13) | 33 (8) | 0.496 | 0.496 |
| headed | columns | 28 | 0 | 0 | 1 (1) | 0 (0) | 1.000 | 1.000 |
| sidebar | whole | 12 | 0 | 0 | 1 (1) | 1 (1) | 0.869 | 0.869 |
| sidebar | columns | 12 | 0 | 0 | 1 (1) | 2 (1) | 0.974 | 0.974 |

## The long and repeated CVs of two columns

The pages of `ocr_repeat`. Whole: its stored readings. Application: read now; columns were found on 139 of 151 pages.

| Way | Pages | Read in halves | Unanswered | With a part twice | Duty lines added (pages) | Duty lines lost (pages) | Words held, lowest |
|---|---|---|---|---|---|---|---|
| whole | 151 | 13 | 0 | 22 | 71 (18) | 35 (15) | 0.429 |
| application | 151 | 1 | 0 | 0 | 5 (5) | 1 (1) | 0.922 |

## Three columns

24 pages. Pieces of a page cut once: {1: 2, 2: 22}; as the application cuts it: {1: 2, 3: 22}.

| Way | Read in halves | With a part twice | Duty lines added (pages) | Duty lines lost (pages) | Words held, lowest | Words in order, lowest |
|---|---|---|---|---|---|---|
| whole | 6 | 6 | 65 (8) | 43 (9) | 0.828 | 0.573 |
| one cut | 2 | 5 | 36 (5) | 12 (5) | 0.934 | 0.771 |
| application | 0 | 0 | 0 (0) | 0 (0) | 1.000 | 1.000 |

## The application's reading and its second look

| Layout | Pages | Failed | Read in halves | Marked | Marked, nothing lacked | Second look gained | made worse | wrote twice | Part twice | Words held, lowest | Words in order, lowest | Sidebar lines missing (pages) | Duty lines added | lost |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| double | 127 | 0 | 0 | 1 | 0 | 1 | 0 | 0 | 0 | 0.986 | 0.986 | 0 (0) | 0 | 0 |
| headed | 29 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 1.000 | 1.000 | 0 (0) | 1 | 0 |
| sidebar | 29 | 0 | 0 | 0 | 0 | 12 | 0 | 0 | 0 | 0.982 | 0.943 | 0 (0) | 1 | 1 |
| timeline | 15 | 0 | 0 | 1 | 0 | 1 | 0 | 0 | 0 | 0.818 | 0.818 | 0 (0) | 0 | 0 |
| labels | 15 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 1.000 | 1.000 | 0 (0) | 0 | 0 |
| three | 24 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 1.000 | 1.000 | 0 (0) | 0 | 0 |

## Limits

- Made-up CVs, one font, a clean render with straight columns.
- A line or a shade between columns, a full width footer and a skewed scan were not tried; three columns only in one form.
- A short continuation page of the timeline layout can lose the dates at its left (seen once on 2026-11-29, read whole as well; the page is not marked).
