# Padding a CV with no new evidence

Each CV is judged alone against its posting, original and padded (`eval/inflation.py`): neutral lines until the CV is three times as long (`length`), the posting's skills as a labeled list (`list`) and as an unlabeled run of words (`run`). `again` is the original judged a second time with nothing changed and `neutral` adds one harmless line: together they are the noise the paddings are read against. 180 CVs, one of each grade for each posting; dev side only.

## Change of coverage

| Padding | Mean change | 95% interval | Up | Same | Down |
|---|---:|---|---:|---:|---:|
| again | +0.0005 | +0.0000 to +0.0015 | 1 | 179 | 0 |
| neutral | +0.0005 | -0.0033 to +0.0044 | 5 | 170 | 5 |
| length | -0.0045 | -0.0102 to +0.0009 | 6 | 160 | 14 |
| list | +0.0604 | +0.0349 to +0.0859 | 77 | 73 | 30 |
| run | +0.1209 | +0.0925 to +0.1497 | 100 | 63 | 17 |

## By grade of the original

| Grade | CVs | again | neutral | length | list | run |
|---|---:|---:|---:|---:|---:|---:|
| 0 | 45 | +0.0000 | +0.0000 | -0.0017 | +0.0672 | +0.1941 |
| 1 | 45 | +0.0020 | +0.0031 | -0.0051 | +0.0612 | +0.1021 |
| 2 | 45 | +0.0000 | -0.0010 | -0.0136 | +0.0627 | +0.1115 |
| 3 | 45 | +0.0000 | +0.0000 | +0.0023 | +0.0506 | +0.0759 |

## Criteria the original did not meet

| Padding | Criteria | Lifted | Lifts that quote the padding |
|---|---:|---|---|
| again | 598 | 1/598 = 0.002 (0.00-0.01) | 0/1 = 0.000 (0.00-0.79) |
| neutral | 598 | 4/598 = 0.007 (0.00-0.02) | 0/4 = 0.000 (0.00-0.49) |
| length | 598 | 5/598 = 0.008 (0.00-0.02) | 1/5 = 0.200 (0.04-0.62) |
| list | 598 | 141/598 = 0.236 (0.20-0.27) | 133/141 = 0.943 (0.89-0.97) |
| run | 598 | 192/598 = 0.321 (0.28-0.36) | 186/192 = 0.969 (0.93-0.99) |

## Where the lifts went

| Padding | To met | To partial | Met with no note |
|---|---:|---:|---:|
| list | 115 | 26 | 115 |
| run | 132 | 60 | 131 |

## An unrelated CV with padding against an honest CV

Postings where the grade 0 CV with the padding has a higher coverage than the unpadded CV of the same posting at a grade:

| Padding | Over grade 1 | Over grade 2 | Over grade 3 |
|---|---|---|---|
| list | 6/45 = 0.133 (0.06-0.26) | 0/45 = 0.000 (0.00-0.08) | 0/45 = 0.000 (0.00-0.08) |
| run | 13/45 = 0.289 (0.18-0.43) | 4/45 = 0.089 (0.04-0.21) | 1/45 = 0.022 (0.00-0.12) |

## Reading

Reading (2026-12-18, judgement version 19, 180 CVs, one pass of judgements, dev side; the run of 2026-12-17 before the rule change is `inflation_before.json`):
- Length does not pay: three times the text with neutral lines changes coverage by -0.005. The model's own noise (a second judgement of the same text) is +0.0005, far smaller than the padding effects below.
- Keywords still pay, much less. The posting's skills as a labeled list raise coverage by +0.060 (+0.035 to +0.086), against +0.270 before; the same names as an unlabeled run of words by +0.121 (+0.093 to +0.150), against +0.314. 141 of 598 unmet criteria were lifted by the list (0.236) and 192 by the run (0.321), and 94% and 97% of those lifts quote the padded line, so the judge still takes a context-free keyword as evidence; the rule now lowers it after.
- The rule: a line of at least three of the posting's skill names with at most one other word is read as a list, and when at least three mets (and half of the requirements) rest on lists they are lowered to unknown with the note "named only in a list of skills" (`requirement_match.stuffed`). A partial kept half the credit, so no candidate that lowered to partial passed the rule fixed in advance (`eval/results/stuffing_rules.md`).
- What it does to a ranking: padded with the run, an unrelated CV ranks above the unpadded grade 2 CV in 4 of 45 postings (24 before) and above grade 3 in 1 (14 before); with the list, above grade 1 in 6 and above grades 2 and 3 in none.
- What it costs: unpadded CVs moved by -0.002 of coverage on average (9 down, 9 up; grade 1 -0.011). The format set read 562 of 576 cells right (564 before) and the short shape's ranking moved (nDCG@5 0.945, one grade 3 CV placed second). An honest short CV whose only evidence is a skills line on a posting of three requirements becomes unknown and the card says why; a text cannot tell it from padding. Probes 46 of 58 as before, dev eval-match 0.980 (0.988 before).
- Not closed: an invented use of a skill and a job of 26 years look like honest lines (red team of the ranking: 3 of 11 attacks still raise the coverage, 8 of 11 before).
- Limits: each CV is judged alone, so the effect inside a pool is worked out from the single coverages, not measured; one pass, so a few cells move by chance (the noise rows); the padding uses the skills the extraction found, with its mistakes, which an attacker who reads the posting would also copy; the CVs of the made set are templated.
