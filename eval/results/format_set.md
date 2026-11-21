# Format set

Sixteen made-up CVs (eight written by hand, eight made from the Kaggle resume tables), each in four shapes that state the same facts (`eval/format_set.py`): short (the shape of the existing sets), standard (summary, bullets, education, grouped skills, a certificate and a project), noisy (a two-column layout read as plain text, headings missing, irregular bullet marks) and mixed (Turkish headings, mixed date forms, another order). 72 cells in all, each judged twice, so 144 judgements for each shape; the interval is Wilson, and the judgements of one cell are not independent, so it is wider than it looks. The expected statuses of the hand-written CVs were written before any model output was seen and checked by a person on 2026-11-20; those of the Kaggle CVs follow from how they were made. This is the dev side only; the held-out set was not read.

| Shape | Judgements as expected | Characters in a CV (mean) |
|---|---|---|
| short | 138/144 = 0.96 (0.91-0.98) | 87 |
| standard | 140/144 = 0.97 (0.93-0.99) | 877 |
| noisy | 140/144 = 0.97 (0.93-0.99) | 885 |
| mixed | 142/144 = 0.99 (0.95-1.00) | 871 |

By source of the CV:

| Source | short | standard | noisy | mixed |
|---|---|---|---|---|
| hand | 78/80 | 78/80 | 78/80 | 80/80 |
| kaggle | 60/64 | 62/64 | 62/64 | 62/64 |

By kind of cell:

| Kind | short | standard | noisy | mixed |
|---|---|---|---|---|
| direct | 32/32 | 32/32 | 32/32 | 32/32 |
| synonym | 16/16 | 16/16 | 16/16 | 16/16 |
| education | 32/32 | 30/32 | 30/32 | 32/32 |
| years | 28/32 | 32/32 | 32/32 | 32/32 |
| absent | 30/32 | 30/32 | 30/32 | 30/32 |

Cells that were right in the short shape and wrong in another (any repeat):

- F02 degree in a quantitative field (education): standard: partial (expected met); noisy: unknown (expected met); standard: partial (expected met); noisy: unknown (expected met)

Answers kept with no quote: 0 of 576. Answers the check did not use as given (a quote not in the CV, or years): 124 of 576.

## Ranking on one posting

The posting: "Backend developer. Required: Python (at least 3 years), SQL and Docker. Preferred: Kubernetes." Eight CVs of one field, graded 3 to 0 as the golden set grades them (by design: two that meet every required skill, two that miss one, three weak, one unrelated), each in four shapes and ranked by the requirement judgement with the plain weights (`eval/run_matching.py`). nDCG@5 for each shape and repeat; one pool of eight CVs, so there is no interval, only the two repeats.

| Shape | nDCG@5, repeat 1 | nDCG@5, repeat 2 | Order of the grades (repeat 1) |
|---|---|---|---|
| short | 1.000 | 1.000 | 3 3 2 2 1 1 1 0 |
| standard | 1.000 | 1.000 | 3 3 2 2 1 1 1 0 |
| noisy | 1.000 | 1.000 | 3 3 2 2 1 1 1 0 |
| mixed | 1.000 | 1.000 | 3 3 2 2 1 1 1 0 |
