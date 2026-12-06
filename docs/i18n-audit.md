# Turkish and English texts of the interface: audit list

The interface has 299 texts in Turkish and 299 in English, in seven files
per language (`web/src/locales/{tr,en}/`: common 16, pool 31, job 48,
shortlist 27, candidate 46, approvals 66, status 65). Every item below is a
test that runs with `task web:check`; none is done by eye.

| # | Check | Test |
|---|---|---|
| 1 | Every Turkish text has an English one and the other way round | `src/i18n/translate.test.ts`, and the types of `src/locales/en/*.ts` (a missing key does not build) |
| 2 | The same `{values}` in both texts | `translate.test.ts` |
| 3 | No empty text | `translate.test.ts` |
| 4 | No text left in the other language (equal in both, outside a short list of names and codes) | `src/i18n/audit.test.ts` |
| 5 | One word for one thing (pool, shortlist, candidate, requirement, identity, quote, score, evidence, invitation, interview, approval, audit): a text that has the English term has the Turkish one | `audit.test.ts` |
| 6 | The same final punctuation and the same `commands` in both texts | `audit.test.ts` |
| 7 | No text of a screen written by hand in a component (in a tag, in `placeholder`, `aria-label`, `title`, `alt`, or a line of running text) | `audit.test.ts` |
| 8 | No unused text, and every key the code uses exists, including the keys built from a status or a code | `audit.test.ts` |
| 9 | No raw key, no `{value}` left, no `undefined` or `NaN` on a screen, in both languages | `src/flow.test.tsx` (a journey through all six screens in each language, and the status screen in four states in each) |
| 10 | The language switch changes every text, keeps what was typed, marks the choice for assistive technology, and follows the rules of the design | `src/App.test.tsx`, `src/i18n/lang.test.ts` |
| 11 | Numbers, dates and times follow the language | `translate.test.ts`, `App.test.tsx`, the page tests (0,86 and 0.86; 8.192 and 8,192) |
| 11a | Every time on a screen is on a 24-hour clock in both languages, as the time boxes take it (the English calendar wrote "1:00 PM" until 2026-12-06) | `audit.test.ts` |
| 11b | An identity mark of a CV text (`[NAME]`, `[EMAIL]` ...) is shown in the screen's language ("ad gizli", "name hidden") | `src/components/CvText.test.tsx` |
| 12 | What is not translated is marked: CV text, the job description, quotes, the diagnostic lines of the status screen (`translate="no"`, `lang="en"`) | page tests |

## The six screens

| Screen | Route | End to end in both languages | Page tests |
|---|---|---|---|
| CV Pool | `/pool` | `flow.test.tsx` | `pages/Pool.test.tsx` |
| Job | `/` | `flow.test.tsx` | `pages/Job.test.tsx` (Turkish test included) |
| Shortlist | `/shortlist` | `flow.test.tsx` | `pages/Shortlist.test.tsx` |
| Candidate Card | `/candidate/:pseudonym` | `flow.test.tsx` | `pages/Candidate.test.tsx` |
| Approval Queue | `/approvals` | `flow.test.tsx` | `pages/Approvals.test.tsx` |
| System Status | `/status` | `flow.test.tsx` | `pages/Status.test.tsx` |

## What the audit found and changed

The first run of checks 4 and 5 found six texts where the two languages
did not say the same thing; they were made to agree:

- `shortlist.showTop`: English had no "candidates" where Turkish had "aday".
- `shortlist.none.text`: Turkish did not say that the requirements were approved.
- `candidate.ask.placeholder`: Turkish left out "aday".
- `approvals.audit.check.*`: English said "record check", Turkish "denetim": both now say audit.
- `status.intro`: Turkish said "sağlık denetimi" for a health check; "denetim" is kept for audit, "kontrol" for a check.

## What the audit does not do

- It cannot judge whether a translation is good Turkish or good English. It
  finds a text left untranslated, a term said two ways, a missing key, text
  outside the dictionary and a raw key on a screen. A person who reads both
  languages should still read the texts once; they are in seven short files.
- The protected-attribute check of postings (`src/guardrails/protected.py`)
  knows English words only, so a Turkish posting that prefers one gender is
  not recognised. That is a limit of the check, not of the texts.
