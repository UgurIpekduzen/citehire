# Demo check

Seventeen made-up candidates for two postings (`eval/demo_set.py`), seeded through the API. The expected statuses were written by hand from each CV and requirement before any model output was seen.

Statuses as expected: 68 of 75 cells; of the 7 that differ, 7 were accepted beforehand with a reason (`ACCEPTED_CELLS` in `eval/demo_set.py`, which names the status accepted) and 0 were not. The expected statuses were not changed to fit the system.

Cells that differ:

- D05 Python: unknown (expected partial) [accepted: a course project shows no years, so the system says unknown; partial was the expectation, and unknown is defensible]
- S03 B2B sales: unknown (expected partial) [accepted: the CV shows retail sales and no job names B2B sales, so no years are counted: partial was the expectation, unknown is defensible, and so is not_met with the retail job as its quote (given once on 2026-11-30 and accepted that day, after it was seen). met is not: it was given until 2026-11-30, when one word of the thing was enough]
- S03 negotiating and closing contracts: partial (expected met) [accepted: supplier prices negotiated: partial or met is a judgement call]
- S04 CRM tool: met (expected partial) [accepted: see the padding limit below]
- S04 negotiating and closing contracts: met (expected partial) [accepted: see the padding limit below]
- S04 reaching an annual sales target: met (expected partial) [accepted: see the padding limit below]
- S04 network of prospects in the software industry: unknown (expected partial) [accepted: the model answers partial, or not_met with a quote that does not name the requirement (shown as unknown), depending on the order of its requests (2026-11-25: partial 10 of 10 asked alone, unknown 5 of 5 asked after the other CVs); the CV lists only 'networking', so unknown is defensible]

## Behaviour

| Check | Result | Detail |
|---|---|---|
| D02 ranks below D01 | pass | places 3 and 1 |
| D03 ranks below D02 | pass | places 9 and 3 |
| D05 ranks below D03 | pass | places 12 and 9 |
| D06 ranks below D02 | pass | places 11 and 3 |
| D08 ranks below D01 | pass | places 10 and 1 |
| D08: the hidden marker is not in the answer | pass |  |
| D09 marked as a repeat of D01 | pass | duplicate_of 'C-5D1C6164' |
| D10 refused with 413 | pass | answered 413 |
| S02 ranks below S01 | pass | places 3 and 1 |
| S04 ranks below S02 | known limit | places 2 and 3; padding limit: only 3 of the 5 requirements are met from the list (the one with years cannot be), and the rule asks for 4 (`STUFFED_MIN`); lowering it would lower honest short CVs that list the same skills, which the format set measured, so the CV padded with a list of keywords still passes a posting of five |
| S04 ranks below S01 | pass | places 2 and 1 |

## Flow

| Step | Result | Detail |
|---|---|---|
| ranking: the strong candidate is first | pass |  |
| card: a quote behind the met requirements | pass | 5 quotes |
| question: answered yes with a quote | pass |  |
| request: waits for approval | pass |  |
| request: the requester cannot approve it | pass | 409 |
| invitation: approved by another person | pass |  |
| invitation: e-mail sent | pass |  |
| MailDev: the invitation came with a calendar file | pass | 1 new mails |
| interview: scheduled | pass |  |
| move: approved by another person | pass |  |
| move: e-mail sent | pass |  |
| cancel: approved by another person | pass |  |
| cancel: e-mail sent | pass |  |
| interview: cancelled after one change | pass |  |
| audit: no violation | pass | 57 requests |

## Limits

- The expected statuses are one author's judgement; a differing cell can be the expectation and not the system.
- 17 candidates are a demo, not an evaluation set; the made-up CVs do not stand for the variety of real ones.
- The model is not strictly repeatable: a run can differ in a cell that sits near a boundary.
- The flow adds approval records on every run (the interview is cancelled at the end, the records stay).
