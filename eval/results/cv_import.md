# Bulk CV import (`task cv-import`) on real PDFs

25 PDFs drawn at random (seed 0) from `data/raw/resume_pdfs` (the Kaggle resume
set, 8,905 PDFs, taken as synthetic), sent one after the other to a second
API with databases of its own (port 8003, `data/import-trial`, `DATA_MODE=demo`,
the text route off), through `POST /cvs/file`: every page read by
`deepseek-ocr`, then identity separation. 2026-11-23, RTX 3060 12 GB.

| Run | Files | Added | Updated | Already in the pool | Failed | Time |
|---|---|---|---|---|---|---|
| 25 PDFs | 25 | 25 | 0 | 0 | 0 | 386 s, 15.5 s a file |
| the first 4 again | 4 | 0 | 0 | 4 | 0 | 62 s, 15.6 s a file |
| a broken PDF, a .txt and a good PDF | 2 sent, 1 skipped | 0 | 0 | 1 | 1 ("the file is not a PDF, PNG or JPEG") | exit code 1 |
| API not running | 2 | 0 | 0 | 0 | 1 | stopped at once, "the API cannot be reached" |

- All 25 PDFs had one page; seconds a file: min 9.4, median 14.1, max 29.5
  (the first files were slower while the model loaded). A 100-file folder takes
  about 25 minutes.
- Reading the same file again gave the same pseudonym and the same content for
  all 4 tried (`unchanged`): the identity values and the text came out the same
  twice.
- The pool of that API held 25 CVs afterwards; the stored text was 1,046 to
  7,681 characters (median 2,688).
- The output of the command holds no file name and no CV text; the files here
  were named 001 to 025 anyway.

## What the stored text still held (a look, not a measurement)

Searched for an `@` and for a run of nine or more digits in the 25 stored
texts, shown only as a shape (letters as `a`, digits as `9`):

- 2 texts with an `@`: one is a line `@ [company]`, the other an address the
  source had already masked with asterisks (`aa***@aaaaa.aaa`); the rules do not
  count a masked address as an e-mail, so it stays. No full address was found.
- 5 texts with a long digit run: all are date ranges (`9999 - 9999`), no phone.
- Names were not checked: nobody knows the real names of these PDFs, so
  whether a name stayed cannot be said from this run.

## Limits

- One machine, one run of 25 files, a one-page sample; a five-page CV takes up
  to five times as long.
- No failure of the OCR model or of the language model was seen, so the
  stop after three answers in a row that the model is not available was tried
  only with a stand-in server (`tests/test_cv_import.py`), not with a model that
  was really missing.
- The command talks to the API of the pool it is given: running it against
  `task api` adds to the working pool.
