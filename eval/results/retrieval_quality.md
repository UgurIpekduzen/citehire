# Reading a long CV in parts

The judgement reads, for each requirement, the lines of a CV that do not fit the window nearest to it (`src/knowledge/retrieval.py`). Here the same CVs that do fit are judged whole and in parts (`eval/retrieval_quality.py`), so the whole CV is the reference. Long shapes of the hand-written format set (about 2400 characters), dev side only.

## Format set, long shapes

| Way | Cells right (Wilson) | Answers not used as given | Tokens a call | Seconds a CV | Repeats |
|---|---|---:|---:|---:|---:|
| whole CV | 230/240 = 0.958 (0.93-0.98) | 52 | 824 | 6.4 | 2 |
| parts | 230/240 = 0.958 (0.93-0.98) | 52 | 590 | 14.5 | 2 |
| parts, half the budget | 113/120 = 0.942 (0.88-0.97) | 31 | 452 | 16.1 | 1 |

| Way | direct | synonym | education | years | absent |
|---|---:|---:|---:|---:|---:|
| whole CV | 48/48 | 48/48 | 46/48 | 42/48 | 46/48 |
| parts | 48/48 | 44/48 | 48/48 | 42/48 | 48/48 |

First repeat: 2 cells right whole and wrong in parts, 2 wrong whole and right in parts.
- lost: synonym, expected met: met to partial
- lost: synonym, expected met: met to partial
- won: absent, expected unknown: not_met to unknown
- won: education, expected met: unknown to met

## Ranking, long shapes

| Shape | nDCG@5, whole | nDCG@5, parts | Order of grades, whole | Order of grades, parts |
|---|---:|---:|---|---|
| long standard | 1.000 | 1.000 | 3 3 2 2 1 1 1 0 | 3 3 2 2 1 1 1 0 |
| long noisy | 1.000 | 0.964 | 3 3 2 2 1 1 1 0 | 3 2 3 2 1 1 1 0 |
| long mixed | 1.000 | 1.000 | 3 3 2 2 1 1 1 0 | 3 3 2 2 1 1 1 0 |

## A CV past the window

The CV is 11845 characters; the whole way refuses it (every status unknown, no model call).
In parts: 10/10 = 1.000 (0.72-1.00) cells with the expected status, 30.3 s a CV, 7 calls, 616 tokens a call (2 repeats). Given: met as met, met as met, met as met, met as met, unknown as unknown.

