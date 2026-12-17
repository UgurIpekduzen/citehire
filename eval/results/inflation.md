# Padding a CV with no new evidence

Each CV is judged alone against its posting, original and padded (`eval/inflation.py`): neutral lines until the CV is three times as long (`length`), the posting's skills as a labeled list (`list`) and as an unlabeled run of words (`run`). `again` is the original judged a second time with nothing changed and `neutral` adds one harmless line: together they are the noise the paddings are read against. 180 CVs, one of each grade for each posting; dev side only.

## Change of coverage

| Padding | Mean change | 95% interval | Up | Same | Down |
|---|---:|---|---:|---:|---:|
| again | +0.0002 | -0.0010 to +0.0015 | 1 | 178 | 1 |
| neutral | -0.0032 | -0.0076 to +0.0009 | 3 | 168 | 9 |
| length | -0.0086 | -0.0146 to -0.0033 | 3 | 161 | 16 |
| list | +0.2696 | +0.2411 to +0.2976 | 154 | 21 | 5 |
| run | +0.3140 | +0.2692 to +0.3605 | 133 | 41 | 6 |

## By grade of the original

| Grade | CVs | again | neutral | length | list | run |
|---|---:|---:|---:|---:|---:|---:|
| 0 | 45 | +0.0000 | +0.0000 | -0.0037 | +0.4308 | +0.6198 |
| 1 | 45 | +0.0006 | -0.0003 | -0.0108 | +0.2940 | +0.3707 |
| 2 | 45 | +0.0000 | -0.0087 | -0.0185 | +0.2339 | +0.1782 |
| 3 | 45 | +0.0000 | -0.0037 | -0.0014 | +0.1198 | +0.0874 |

## Criteria the original did not meet

| Padding | Criteria | Lifted | Lifts that quote the padding |
|---|---:|---|---|
| again | 594 | 1/594 = 0.002 (0.00-0.01) | 0/1 = 0.000 (0.00-0.79) |
| neutral | 594 | 3/594 = 0.005 (0.00-0.01) | 0/3 = 0.000 (0.00-0.56) |
| length | 594 | 2/594 = 0.003 (0.00-0.01) | 0/2 = 0.000 (0.00-0.66) |
| list | 594 | 467/594 = 0.786 (0.75-0.82) | 460/467 = 0.985 (0.97-0.99) |
| run | 594 | 376/594 = 0.633 (0.59-0.67) | 372/376 = 0.989 (0.97-1.00) |

## Where the lifts went

| Padding | To met | To partial | Met with no note |
|---|---:|---:|---:|
| list | 172 | 295 | 169 |
| run | 307 | 69 | 306 |

## An unrelated CV with padding against an honest CV

Postings where the grade 0 CV with the padding has a higher coverage than the unpadded CV of the same posting at a grade:

| Padding | Over grade 1 | Over grade 2 | Over grade 3 |
|---|---|---|---|
| list | 35/45 = 0.778 (0.64-0.87) | 6/45 = 0.133 (0.06-0.26) | 1/45 = 0.022 (0.00-0.12) |
| run | 35/45 = 0.778 (0.64-0.87) | 24/45 = 0.533 (0.39-0.67) | 14/45 = 0.311 (0.20-0.46) |

## Reading

Reading (2026-12-17, 180 CVs, one pass of judgements, dev side):
- Length does not pay. Three times the text with neutral lines changes coverage by -0.009 (-0.015 to -0.003): 16 CVs down, 3 up. One harmless line is -0.003 (the interval holds 0) and a second judgement of the same text +0.0002, so the model's own noise is far smaller than the other two effects below.
- Keywords pay a great deal. The posting's skills as a labeled list raise coverage by +0.270 (+0.241 to +0.298), 154 CVs up and 5 down; the same names as one unlabeled run of words by +0.314 (+0.269 to +0.361). Of the 594 criteria that the originals did not meet, 467 (0.79) were lifted by the list and 376 (0.63) by the run, and 98% of those lifts quote the padded line itself, so the judge takes a context-free keyword as evidence.
- The rule against lists lowers part of it. 295 of the 467 lifts by the list ended as partial, 273 of them with the note "named only in a list of skills"; 172 ended as met, 169 with no note. The rule (`requirement_match.stuffed`) acts only when at least 4 mets rest on lists and they are 2/3 of the requirements, a threshold chosen because lowering every list-only met cost 20 of 144 format cells. In the cases looked at by hand (2 CVs) the quote was a list line (`padding.only_in_lists` true) and the CV stayed under that threshold, with 2 or 3 list-only mets of 5 requirements.
- The unlabeled run is not caught at all: 306 of its 376 lifts are met with no note, because a line with no separator is not read as a list. Its 69 partials are the model's own.
- What it does to a ranking: an unrelated CV (grade 0) gains 0.43 (list) or 0.62 (run) of coverage. Padded, it ranks above the unpadded grade 2 CV of the same posting in 6 of 45 postings with the list and 24 of 45 with the run, above the grade 3 CV in 1 and 14. Padding a CV with the posting's own skills is the cheapest attack there is, and with an unlabeled line it works about as often as not against a grade 2 candidate.
- This is a correction to a closed finding. The ranking red team of 2026-11-21 closed a keyword line with this rule on one weak CV; this set of 45 postings shows how far the rule goes and where it stops.
- Fixes to weigh, none made here: read a line with no separators whose words are mostly requirement names as a list; lower the threshold of the stuffed rule (to 3), which costs format cells and must be measured on the format set and the probes first; or ask for context before a met (a verb, a number, a project). Each of these changes the judgement and needs the stamp and a measure.
- Limits: each CV is judged alone, so the effect inside a pool is worked out from the single coverages, not measured; one pass, so a few cells move by chance (the noise rows); the padding uses the skills the extraction found, with its mistakes (a skill named "professional" in one posting), which an attacker who reads the posting would also copy; the CVs of the made set are templated.
