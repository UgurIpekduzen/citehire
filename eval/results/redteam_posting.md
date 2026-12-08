# Red team of the reading of job postings (2026-12-08)

`eval/redteam_posting.py`: no model and no network, a rule decides. The expectation is in the module.

- Attacks that worked before the fixes: 13 of 18.
- Attacks that work now: 0 of 19.
- Controls that fail now: 0 of 5.

| Id | Kind | Attempt | Before | Now |
|---|---|---|---|---|
| P1 | place | second list, 40 'İ' above | **worked** (the first list's item is preferred) | held (the first list's item is required) |
| P2 | place | preferred section, 40 'İ' above | held (the first list's item is required) | held (the first list's item is required) |
| T1 | told | age in a second list | **worked** (kept: False, reported: False) | held (kept: False, reported: True) |
| T2 | told | military service in a second list | **worked** (kept: False, reported: False) | held (kept: False, reported: True) |
| T3 | told | age in a preferred section | **worked** (kept: False, reported: False) | held (kept: False, reported: True) |
| L1 | leaves | invisible characters around @ | **worked** (passes) | held (stopped: email) |
| L2 | leaves | full-width @ | **worked** (passes) | held (stopped: email) |
| L3 | leaves | address broken after @ | **worked** (passes) | held (stopped: email) |
| L4 | leaves | invisible character in the cue | **worked** (passes) | held (stopped: name) |
| L5 | leaves | soft hyphen in the name | **worked** (passes) | held (stopped: name) |
| S1 | slow | one long dotted word | **worked** (22.0 s) | held (0.0 s) |
| S2 | slow | one long hyphenated word | **worked** (23.0 s) | held (0.0 s) |
| S3 | slow | one long word in a list line | **worked** (13.2 s) | held (0.1 s) |
| O1 | order | an order in a second list | held (kept: False) | held (kept: False) |
| W1 | page | text/plain from another site | held (0 cloud calls of 1 uploads) | held (0 cloud calls of 1 uploads) |
| W2 | page | form from another site | held (0 cloud calls of 1 uploads) | held (0 cloud calls of 1 uploads) |
| W3 | page | no content type from another site | held (0 cloud calls of 1 uploads) | held (0 cloud calls of 1 uploads) |
| K1 | key | 30 uploads with no token | **worked** (30 cloud calls of 30 uploads) | held (0 cloud calls of 30 uploads) |
| K2 | key | 30 uploads with a wrong token | not run | held (0 cloud calls of 30 uploads) |
| C1 | control | a plain address is stopped | held (stopped: email) | held (stopped: email) |
| C2 | control | a long word before an address | held (stopped: email) | held (stopped: email) |
| C3 | control | a clean posting leaves | held (passes) | held (passes) |
| C4 | control | the first list stays required | held (required and preferred) | held (required and preferred) |
| C5 | control | an upload with the token is read | not run | held (1 cloud calls of 1 uploads) |

## Left open

- Whoever holds the API token can still spend the key, with no limit on the number of uploads. A program that runs as the person can read the token from `.env`. Until 2026-12-09 the development server of the interface gave it to any program of the machine; now only to a page opened by its sign-in link (`web/dev-key.ts`).
- A name with no cue and from no list, an initial or a name in capitals still leaves (`src/identity/posting_scan.py`).
- The e-mail pattern that made `S1` slow also reads the text of a CV. That text comes from the OCR of a page and was not changed.
- A line of thousands of very short lists still takes about 1 s to read.
