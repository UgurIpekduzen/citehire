# Identity separation: the unseen sets read from page images

`eval/identity_unseen_ocr.py`, 158 pages texts, code 8cfbe9a with uncommitted changes. Every value is made up. The expectations are in the module and were written before the first page was read.

## Values the OCR model read letter for letter

| What | given | guessed | tagger |
|---|---|---|---|
| cvs | 158 | 158 | 158 |
| name left | 0 | 0 | 0 |
| name left, held back | 0 | 23 | 4 |
| email left | 0 | 0 | 0 |
| phone left | 0 | 0 | 0 |
| dates lost | 0 | 0 | 0 |
| addresses | 122 | 122 | 122 |
| address left | 0 | 0 | 0 |

## Values it did not read letter for letter

Pages not read: 0. Misread: name 0, email 1, phone 0, address 0.

| Something close still there | given | guessed | tagger |
|---|---|---|---|
| misread name | 0 | 0 | 0 |
| misread email | 0 | 1 | 0 |

## Against the expectations

Every expectation held.

## Limits

- The sets were already judged as text and the rules changed after some of that; only the pages are new.
- A clean render in one font: a real scan is worse.
- A misread value changed past recognising is not seen.
