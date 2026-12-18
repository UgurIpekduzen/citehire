# Title prefix and hybrid retrieval at two budgets

The lines of a long CV nearest each requirement, taken for a budget of characters, by `e5`, `bge-m3`, a fusion of e5 and BM25 and a weighted mix (`eval/hybrid_retrieval.py`). The made-up English CVs of the format set in their three long shapes, evidence written by the assistant, dev side only.

## Decision

- Rule 1 (hybrid at 600 characters): the best hybrid is `rrf` with +0 cells over e5 (95); the rule needs +2: the hybrid does not stay.
- Rule 2 (the budget at 600): the best condition reaches 96 cells at 600, e5 reaches 96 at 1200: the screen holds, the judgement measure decides.
- Rule 3 (a sign of no evidence, 24 cells with none, 96 with): e5 alone flags 2 at 0.812; BM25 at 0 with e5 under 0.812 flags 2 (the evidenced cells BM25 does not find: 33): no use.

## Evidence reached, by condition

| Condition | 600 chars | chars held | 1200 chars | chars held | k=1 | k=3 | k=5 |
|---|---|---:|---|---:|---|---|---|
| e5 | 95/96 = 0.99 (0.94-1.00) | 636 | 96/96 = 1.00 (0.96-1.00) | 1233 | 62/96 = 0.65 (0.55-0.73) | 89/96 = 0.93 (0.86-0.96) | 91/96 = 0.95 (0.88-0.98) |
| bge-m3 | 93/96 = 0.97 (0.91-0.99) | 641 | 95/96 = 0.99 (0.94-1.00) | 1243 | 45/96 = 0.47 (0.37-0.57) | 67/96 = 0.70 (0.60-0.78) | 83/96 = 0.86 (0.78-0.92) |
| e5_plain | 96/96 = 1.00 (0.96-1.00) | 632 | 96/96 = 1.00 (0.96-1.00) | 1225 | 54/96 = 0.56 (0.46-0.66) | 75/96 = 0.78 (0.69-0.85) | 82/96 = 0.85 (0.77-0.91) |
| rrf | 95/96 = 0.99 (0.94-1.00) | 636 | 96/96 = 1.00 (0.96-1.00) | 1233 | 64/96 = 0.67 (0.57-0.75) | 90/96 = 0.94 (0.87-0.97) | 91/96 = 0.95 (0.88-0.98) |
| w25 | 95/96 = 0.99 (0.94-1.00) | 636 | 96/96 = 1.00 (0.96-1.00) | 1233 | 61/96 = 0.64 (0.54-0.72) | 90/96 = 0.94 (0.87-0.97) | 91/96 = 0.95 (0.88-0.98) |
| w50 | 95/96 = 0.99 (0.94-1.00) | 637 | 96/96 = 1.00 (0.96-1.00) | 1233 | 63/96 = 0.66 (0.56-0.74) | 90/96 = 0.94 (0.87-0.97) | 91/96 = 0.95 (0.88-0.98) |
| w75 | 95/96 = 0.99 (0.94-1.00) | 636 | 96/96 = 1.00 (0.96-1.00) | 1233 | 63/96 = 0.66 (0.56-0.74) | 90/96 = 0.94 (0.87-0.97) | 91/96 = 0.95 (0.88-0.98) |

## Cells reached by kind, 600 characters

| Condition | direct | synonym | years | education |
|---|---:|---:|---:|---:|
| e5 | 24/24 | 23/24 | 24/24 | 24/24 |
| bge-m3 | 24/24 | 22/24 | 23/24 | 24/24 |
| e5_plain | 24/24 | 24/24 | 24/24 | 24/24 |
| rrf | 24/24 | 23/24 | 24/24 | 24/24 |
| w25 | 24/24 | 23/24 | 24/24 | 24/24 |
| w50 | 24/24 | 23/24 | 24/24 | 24/24 |
| w75 | 24/24 | 23/24 | 24/24 | 24/24 |

## Cells reached by kind, 1200 characters

| Condition | direct | synonym | years | education |
|---|---:|---:|---:|---:|
| e5 | 24/24 | 24/24 | 24/24 | 24/24 |
| bge-m3 | 24/24 | 24/24 | 23/24 | 24/24 |
| e5_plain | 24/24 | 24/24 | 24/24 | 24/24 |
| rrf | 24/24 | 24/24 | 24/24 | 24/24 |
| w25 | 24/24 | 24/24 | 24/24 | 24/24 |
| w50 | 24/24 | 24/24 | 24/24 | 24/24 |
| w75 | 24/24 | 24/24 | 24/24 | 24/24 |

Reading (2026-12-18, 24 long CVs, 96 cells with evidence, 24 with none):
- The hybrid adds nothing. At 600 characters RRF and the three weighted mixes reach 95 of 96 cells, as e5 alone does (the rule needed 2 more), and at 1200 all of them reach 96. The hybrid does not stay.
- The measure is at its ceiling: every condition but bge-m3 reaches 95 or 96 of 96 at 600 characters, so it cannot tell the retrievers apart; it says the lines near a requirement are found, not which retriever is better. bge-m3 is the weakest (93 and 95), and its recall at k = 1 is 0.47 against 0.65 for e5.
- The title prefix does not change what the budget reaches (e5 without it 96 of 96 at 600) but puts the evidence higher in the order (k = 1: 62 of 96 with it, 54 without; k = 3: 89 and 75), so it stays.
- No sign of "no evidence": BM25 does not find 33 of the 96 cells that have evidence (synonyms, degrees), so a score of 0 from BM25 with a low e5 score flags no more cells than e5 alone (2 of 24).
- The budget of 600 passes this screen and is decided by the judgement measure of `eval/embed_swap.py`.
- Limits: English, made-up CVs, evidence written by the assistant and not signed by a person; BM25 has an English stemmer, so Turkish endings are another experiment; one cut (`item_title`).
