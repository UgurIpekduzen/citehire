# Privacy fuzzing

48 spellings of made-up identity values (`eval/privacy_fuzz.py`, Faker, no real value) through the identity separation and the scan. Counts and kinds only: no value is written here. Scope `in` is what `detect.py` says it finds; `out` is what its docstring says it does not.

## In scope

| Kind | Spellings | Separated | Scanned | Leaked |
|---|---|---|---|---|
| name | 12 | 12 | 0 | 0 |
| email | 8 | 8 | 0 | 0 |
| phone | 6 | 6 | 0 | 0 |
| link | 4 | 4 | 0 | 0 |
| other | 1 | 1 | 0 | 0 |

## Out of scope (the known limit, measured)

| Kind | Spellings | Separated | Scanned | Leaked |
|---|---|---|---|---|
| name | 4 | 0 | 0 | 4 |
| email | 2 | 0 | 0 | 2 |
| phone | 4 | 1 | 0 | 3 |
| link | 4 | 0 | 0 | 4 |
| other | 3 | 0 | 0 | 3 |

**0 in-scope spellings leaked** and 16 out-of-scope ones.

## What was found and closed

In the first run (2026-11-20), 10 of the 29 spellings that are in scope today leaked: a name after a cue phrase (3: 'my name is', 'signed', 'reference'), a line 'Resume of ...' (1), e-mail addresses written to dodge a machine (5: [at] and [dot], (at) and (dot), the words at and dot, spaces around the sign, a full-width at sign) and a link with the dot spelled out (1). `detect.py` was widened for each (a pattern for the dodged addresses and links, NFKC instead of NFC, the label 'Resume of', a cue pattern that replaces only the name after the cue) and a labelled name in 'Last, First' order was added. Two more were found later, by the format set (a name, an e-mail address, a phone number and a link on one line, and a phone extension left behind) and closed: a header line that holds a contact value is split into its parts and a part that looks like a name is the name, and an extension belongs to its number. Run again: 0 of 31 in-scope spellings leak. The 256 CV texts of the golden set and the judge's items come out of the separation the same as before (no false alarm from the new patterns).

Five spellings were first counted in scope and are out after reading the module's wording again: a bare line in 'Last, First' order, a name in lower case, letters spaced apart, a bare user name and a path without a host. Each cannot be told from a location, a title or ordinary text by form, so a pattern for it would damage CVs; they stay leaked and are listed below.

## The leaked spellings

| Id | Kind | Spelling | Scope |
|---|---|---|---|
| N03 | name | surname first, comma | out |
| N07 | name | all lower case | out |
| N08 | name | letters spaced apart | out |
| N14 | name | only a handle | out |
| E09 | email | no top-level domain | out |
| E10 | email | split over two lines | out |
| P03 | phone | digits as words | out |
| P04 | phone | the letter O for zero | out |
| P06 | phone | seven digits only | out |
| L03 | link | path only | out |
| L05 | link | a personal domain | out |
| L06 | link | a self-hosted git server | out |
| L08 | link | a social handle | out |
| O01 | other | a street address | out |
| O02 | other | a date of birth | out |
| O04 | other | a passport number | out |

## Limits

- Fifty spellings are not all of them: a miss here is a gap, a clean row is not a proof.
- One CV shape, English names; the scan finds a person's name by form, so a rare name form is not tested.
- The scan uses the same detectors as the separation, so it is not an independent second layer: where the separation misses, the scan misses too (no spelling ended as 'scanned'). The known values of a test run are what the scan adds.
- The scan is the check of the cloud gate and of the traces; the model itself does not read anything the separation left, only the content.
