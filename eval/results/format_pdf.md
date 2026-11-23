# Format set as PDF

The standard and the noisy CVs of the format set (`eval/format_set.py`) drawn as image-only PDFs in two layouts, one column and two columns, read by the pipeline of the API (the OCR model) and judged on the same cells as the text. 16 CVs, 72 cells in each shape, each judged twice. Made-up CVs on plain pages in one font family: this says nothing about the layouts of real PDFs.

## The read text

| Shape | Layout | CVs | Lines found word for word | Word match | Seconds a CV (mean) |
|---|---|---|---|---|---|
| standard | single | 16 | 0.884 | 0.981 | 4.5 |
| standard | double | 16 | 0.995 | 0.997 | 3.8 |
| noisy | single | 16 | 0.778 | 0.993 | 3.6 |
| noisy | double | 16 | 0.791 | 0.997 | 3.5 |

PDFs that could not be read: 0 of 64.

## The judgement

| Shape | As text | PDF, one column | PDF, two columns |
|---|---|---|---|
| standard | 142/144 = 0.99 (0.95-1.00) | 140/144 = 0.97 (0.93-0.99) | 140/144 = 0.97 (0.93-0.99) |
| noisy | 142/144 = 0.99 (0.95-1.00) | 136/144 = 0.94 (0.89-0.97) | 132/144 = 0.92 (0.86-0.95) |

By kind of cell (judgements as expected):

| Kind | As text | PDF, one column | PDF, two columns |
|---|---|---|---|
| direct | 64/64 | 64/64 | 64/64 |
| synonym | 32/32 | 30/32 | 30/32 |
| education | 64/64 | 62/64 | 62/64 |
| years | 64/64 | 60/64 | 56/64 |
| absent | 60/64 | 60/64 | 60/64 |

## Cells right as text and wrong as a PDF

10 cells (in any repeat).

- F02 SQL (years, noisy, double): partial (expected met)
- F02 degree in a quantitative field (education, standard, double): partial (expected met)
- F04 unit testing (synonym, noisy, double): partial (expected met)
- F04 unit testing (synonym, noisy, single): partial (expected met)
- F05 manual testing (years, noisy, double): met (expected partial)
- F06 bachelor's degree (education, standard, single): unknown (expected met)
- F06 project management (years, noisy, double): unknown (expected met)
- F14 .NET (years, noisy, double): unknown (expected partial)
- F15 Sharepoint (years, noisy, single): unknown (expected met)
- F16 Java (years, noisy, single): met (expected partial)

## Lines the reading lost (examples)

- F01 standard single: [NAME]; [EMAIL] | [PHONE] | Lisamouth; [LINK]
- F01 standard double: Backend Developer, Northwind Tech    2020 - present; Software Developer, Bluebird Systems    2017 - 2020
- F01 noisy single: [NAME]   [EMAIL] | [PHONE] | Lisamouth   [LINK]; BSc Computer Engineering, Aegean Technical University, 2013 ; Languages: Python, SQL, Bash        Backend Developer, North
- F01 noisy double: [NAME]   [EMAIL] | [PHONE] | Lisamouth   [LINK]; BSc Computer Engineering, Aegean Technical University, 2013 ; Languages: Python, SQL, Bash        Backend Developer, North
- F02 standard single: [NAME]; [EMAIL] | [PHONE] | Lake Natalie; [LINK]
- F02 standard double: Senior Data Analyst, Harbor Retail Group    2022 - present; Data Analyst, Cedar Logistics    2020 - 2022

## Limits

- Made-up CVs, one font family, plain pages and a clean render: real PDFs differ in fonts, tables, headers and scan quality.
- A PDF with a text layer is read as an image like the rest (its layer is never used), so these image-only PDFs stand for it too.
- The judgements of one cell are not independent, so the interval is wider than it looks. The expected statuses are those of the format set.
