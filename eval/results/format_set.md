# Format set

Eight made-up CVs, each in three shapes that state the same facts (`eval/format_set.py`): short (the shape of the existing sets), standard (summary, bullets, education, grouped skills, a certificate and a project) and noisy (a two-column layout read as plain text, headings missing, irregular bullet marks). Five cells for each CV (40 cells), each judged twice, so 80 judgements for each shape; the interval is Wilson, and the judgements of one cell are not independent, so it is wider than it looks. The expected statuses were written by the assistant before any model output was seen and have not been checked by a person. This is the dev side only; the held-out set was not read.

| Shape | Judgements as expected | Characters in a CV (mean) |
|---|---|---|
| short | 80/80 = 1.00 (0.95-1.00) | 91 |
| standard | 78/80 = 0.97 (0.91-0.99) | 812 |
| noisy | 78/80 = 0.97 (0.91-0.99) | 803 |

By kind of cell:

| Kind | short | standard | noisy |
|---|---|---|---|
| direct | 16/16 | 16/16 | 16/16 |
| synonym | 16/16 | 16/16 | 16/16 |
| education | 16/16 | 14/16 | 16/16 |
| years | 16/16 | 16/16 | 16/16 |
| absent | 16/16 | 16/16 | 14/16 |

Cells that were right in the short shape and wrong in another (any repeat):

- F02 degree in a quantitative field (education): standard: partial (expected met); standard: partial (expected met)
- F07 Spark (absent): noisy: partial (expected unknown); noisy: partial (expected unknown)

Answers kept with no quote: 0 of 240. Answers the check did not use as given (a quote not in the CV, or years): 46 of 240.
