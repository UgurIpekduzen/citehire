# Chunking strategies and evidence recall

Five ways of cutting a CV (`eval/chunking.py`) against three retrievers: BM25 and the two embeddings of the embedding ablation. The evidence of each requirement was written down before any retrieval was run (`eval/chunk_gold.py`). The query is the requirement's name. A chunk with no word of the query is not found by BM25. Dev side only; the held-out side was not read.

n = 192 cells with evidence and 48 without, from 8 hand-written made-up CVs in 6 shapes (48 CVs): the 3 layouts of the format set (about 806 characters) and the same 3 with eight older jobs added (about 2441 characters). The cells of one CV are not independent and the CVs are English, so the intervals (Wilson) are wider than they look. On the short CVs three chunks of the larger strategies are most of the CV, so their recall says little; the budget columns (chunks taken in rank order while the total is under 250 or 500 characters) compare strategies at the same prompt size.

## Long CVs: recall and prompt size (n = 96 cells)

| Strategy | Retriever | Recall@1 | Recall@3 | Recall@5 | Chars top 3 | Recall, 250 chars | Recall, 500 chars | Chars taken (250, 500) | Chunks a CV | Chars a chunk |
|---|---|---|---|---|---:|---|---|---|---:|---:|
| fixed40 | bm25 | 0.46 (0.36-0.56) | 0.61 (0.51-0.71) | 0.64 (0.54-0.72) | 331 | 0.48 (0.38-0.58) | 0.60 (0.50-0.70) | 175 and 294 | 13.5 | 223 |
| fixed40 | bge-m3 | 0.76 (0.67-0.83) | 0.98 (0.93-0.99) | 1.00 (0.96-1.00) | 724 | 0.84 (0.76-0.90) | 0.95 (0.88-0.98) | 343 and 609 | 13.5 | 223 |
| fixed40 | e5 | 0.76 (0.67-0.83) | 0.98 (0.93-0.99) | 1.00 (0.96-1.00) | 727 | 0.82 (0.73-0.89) | 0.96 (0.90-0.98) | 343 and 609 | 13.5 | 223 |
| fixed100 | bm25 | 0.55 (0.45-0.65) | 0.64 (0.54-0.72) | 0.64 (0.54-0.72) | 566 | 0.57 (0.47-0.67) | 0.60 (0.50-0.70) | 311 and 345 | 5.2 | 532 |
| fixed100 | bge-m3 | 0.86 (0.78-0.92) | 1.00 (0.96-1.00) | 1.00 (0.96-1.00) | 1625 | 0.90 (0.82-0.94) | 0.94 (0.87-0.97) | 581 and 659 | 5.2 | 532 |
| fixed100 | e5 | 0.86 (0.78-0.92) | 1.00 (0.96-1.00) | 1.00 (0.96-1.00) | 1609 | 0.89 (0.81-0.93) | 0.94 (0.87-0.97) | 584 and 647 | 5.2 | 532 |
| section | bm25 | 0.44 (0.34-0.54) | 0.57 (0.47-0.67) | 0.61 (0.51-0.71) | 1002 | 0.53 (0.43-0.63) | 0.61 (0.51-0.71) | 922 and 1103 | 4.0 | 1144 |
| section | bge-m3 | 0.72 (0.62-0.80) | 0.95 (0.88-0.98) | 1.00 (0.96-1.00) | 1894 | 0.90 (0.82-0.94) | 1.00 (0.96-1.00) | 1791 and 2298 | 4.0 | 1144 |
| section | e5 | 0.72 (0.62-0.80) | 0.94 (0.87-0.97) | 1.00 (0.96-1.00) | 1910 | 0.91 (0.83-0.95) | 1.00 (0.96-1.00) | 1785 and 2297 | 4.0 | 1144 |
| item | bm25 | 0.39 (0.29-0.49) | 0.45 (0.35-0.55) | 0.48 (0.38-0.58) | 83 | 0.48 (0.38-0.58) | 0.49 (0.39-0.59) | 103 and 115 | 49.4 | 47 |
| item | bge-m3 | 0.48 (0.38-0.58) | 0.60 (0.50-0.70) | 0.77 (0.68-0.84) | 153 | 0.78 (0.69-0.85) | 0.86 (0.78-0.92) | 282 and 528 | 49.4 | 47 |
| item | e5 | 0.56 (0.46-0.66) | 0.78 (0.69-0.85) | 0.85 (0.77-0.91) | 167 | 0.86 (0.78-0.92) | 0.97 (0.91-0.99) | 280 and 531 | 49.4 | 47 |
| item_title | bm25 | 0.41 (0.31-0.51) | 0.56 (0.46-0.66) | 0.57 (0.47-0.67) | 102 | 0.57 (0.47-0.67) | 0.57 (0.47-0.67) | 118 and 146 | 49.4 | 65 |
| item_title | bge-m3 | 0.47 (0.37-0.57) | 0.70 (0.60-0.78) | 0.86 (0.78-0.92) | 165 | 0.90 (0.82-0.94) | 0.96 (0.90-0.98) | 287 and 542 | 49.4 | 65 |
| item_title | e5 | 0.65 (0.55-0.73) | 0.93 (0.86-0.96) | 0.95 (0.88-0.98) | 192 | 0.96 (0.90-0.98) | 0.99 (0.94-1.00) | 291 and 546 | 49.4 | 65 |

## Short CVs: recall and prompt size (n = 96 cells)

| Strategy | Retriever | Recall@1 | Recall@3 | Recall@5 | Chars top 3 | Recall, 250 chars | Recall, 500 chars | Chars taken (250, 500) | Chunks a CV | Chars a chunk |
|---|---|---|---|---|---:|---|---|---|---:|---:|
| fixed40 | bm25 | 0.50 (0.40-0.60) | 0.61 (0.51-0.71) | 0.64 (0.54-0.72) | 327 | 0.52 (0.42-0.62) | 0.60 (0.50-0.70) | 182 and 302 | 4.1 | 236 |
| fixed40 | bge-m3 | 0.77 (0.68-0.84) | 0.98 (0.93-0.99) | 1.00 (0.96-1.00) | 726 | 0.90 (0.82-0.94) | 0.96 (0.90-0.98) | 351 and 617 | 4.1 | 236 |
| fixed40 | e5 | 0.76 (0.67-0.83) | 0.97 (0.91-0.99) | 1.00 (0.96-1.00) | 717 | 0.86 (0.78-0.92) | 0.95 (0.88-0.98) | 348 and 628 | 4.1 | 236 |
| fixed100 | bm25 | 0.59 (0.49-0.69) | 0.66 (0.56-0.74) | 0.66 (0.56-0.74) | 418 | 0.59 (0.49-0.69) | 0.65 (0.55-0.73) | 297 and 359 | 1.8 | 507 |
| fixed100 | bge-m3 | 0.90 (0.82-0.94) | 1.00 (0.96-1.00) | 1.00 (0.96-1.00) | 867 | 0.91 (0.83-0.95) | 1.00 (0.96-1.00) | 566 and 708 | 1.8 | 507 |
| fixed100 | e5 | 0.89 (0.81-0.93) | 1.00 (0.96-1.00) | 1.00 (0.96-1.00) | 867 | 0.90 (0.82-0.94) | 1.00 (0.96-1.00) | 555 and 718 | 1.8 | 507 |
| section | bm25 | 0.46 (0.36-0.56) | 0.59 (0.49-0.69) | 0.61 (0.51-0.71) | 308 | 0.57 (0.47-0.67) | 0.61 (0.51-0.71) | 294 and 315 | 4.0 | 365 |
| section | bge-m3 | 0.72 (0.62-0.80) | 0.97 (0.91-0.99) | 1.00 (0.96-1.00) | 610 | 0.94 (0.87-0.97) | 1.00 (0.96-1.00) | 566 and 693 | 4.0 | 365 |
| section | e5 | 0.78 (0.69-0.85) | 0.96 (0.90-0.98) | 1.00 (0.96-1.00) | 603 | 0.95 (0.88-0.98) | 1.00 (0.96-1.00) | 571 and 687 | 4.0 | 365 |
| item | bm25 | 0.40 (0.30-0.50) | 0.45 (0.35-0.55) | 0.48 (0.38-0.58) | 86 | 0.48 (0.38-0.58) | 0.49 (0.39-0.59) | 101 and 114 | 17.4 | 52 |
| item | bge-m3 | 0.49 (0.39-0.59) | 0.61 (0.51-0.71) | 0.78 (0.69-0.85) | 167 | 0.79 (0.70-0.86) | 0.90 (0.82-0.94) | 286 and 534 | 17.4 | 52 |
| item | e5 | 0.56 (0.46-0.66) | 0.78 (0.69-0.85) | 0.85 (0.77-0.91) | 167 | 0.86 (0.78-0.92) | 0.97 (0.91-0.99) | 281 and 542 | 17.4 | 52 |
| item_title | bm25 | 0.42 (0.32-0.52) | 0.56 (0.46-0.66) | 0.57 (0.47-0.67) | 103 | 0.57 (0.47-0.67) | 0.57 (0.47-0.67) | 117 and 143 | 17.4 | 61 |
| item_title | bge-m3 | 0.48 (0.38-0.58) | 0.71 (0.61-0.79) | 0.88 (0.79-0.93) | 179 | 0.91 (0.83-0.95) | 0.97 (0.91-0.99) | 291 and 542 | 17.4 | 61 |
| item_title | e5 | 0.65 (0.55-0.73) | 0.93 (0.86-0.96) | 0.95 (0.88-0.98) | 193 | 0.96 (0.90-0.98) | 0.99 (0.94-1.00) | 292 and 555 | 17.4 | 61 |

## Recall at 3 by shape

| Strategy | Retriever | standard | noisy | mixed | long standard | long noisy | long mixed |
|---|---|---:|---:|---:|---:|---:|---:|
| fixed40 | bm25 | 19/32 | 21/32 | 19/32 | 19/32 | 21/32 | 19/32 |
| fixed40 | bge-m3 | 31/32 | 32/32 | 31/32 | 31/32 | 32/32 | 31/32 |
| fixed40 | e5 | 31/32 | 32/32 | 30/32 | 32/32 | 32/32 | 30/32 |
| fixed100 | bm25 | 21/32 | 21/32 | 21/32 | 20/32 | 21/32 | 20/32 |
| fixed100 | bge-m3 | 32/32 | 32/32 | 32/32 | 32/32 | 32/32 | 32/32 |
| fixed100 | e5 | 32/32 | 32/32 | 32/32 | 32/32 | 32/32 | 32/32 |
| section | bm25 | 19/32 | 21/32 | 17/32 | 18/32 | 21/32 | 16/32 |
| section | bge-m3 | 31/32 | 32/32 | 30/32 | 30/32 | 32/32 | 29/32 |
| section | e5 | 30/32 | 32/32 | 30/32 | 30/32 | 32/32 | 28/32 |
| item | bm25 | 13/32 | 18/32 | 12/32 | 13/32 | 18/32 | 12/32 |
| item | bge-m3 | 16/32 | 27/32 | 16/32 | 16/32 | 26/32 | 16/32 |
| item | e5 | 23/32 | 30/32 | 22/32 | 23/32 | 30/32 | 22/32 |
| item_title | bm25 | 18/32 | 18/32 | 18/32 | 18/32 | 18/32 | 18/32 |
| item_title | bge-m3 | 19/32 | 27/32 | 22/32 | 19/32 | 26/32 | 22/32 |
| item_title | e5 | 29/32 | 30/32 | 30/32 | 29/32 | 30/32 | 30/32 |

## Recall at a budget of 500 characters by shape

| Strategy | Retriever | standard | noisy | mixed | long standard | long noisy | long mixed |
|---|---|---:|---:|---:|---:|---:|---:|
| fixed40 | bm25 | 18/32 | 21/32 | 19/32 | 18/32 | 21/32 | 19/32 |
| fixed40 | bge-m3 | 30/32 | 31/32 | 31/32 | 30/32 | 31/32 | 30/32 |
| fixed40 | e5 | 30/32 | 31/32 | 30/32 | 31/32 | 31/32 | 30/32 |
| fixed100 | bm25 | 21/32 | 20/32 | 21/32 | 19/32 | 19/32 | 20/32 |
| fixed100 | bge-m3 | 32/32 | 32/32 | 32/32 | 30/32 | 28/32 | 32/32 |
| fixed100 | e5 | 32/32 | 32/32 | 32/32 | 28/32 | 30/32 | 32/32 |
| section | bm25 | 19/32 | 21/32 | 19/32 | 19/32 | 21/32 | 19/32 |
| section | bge-m3 | 32/32 | 32/32 | 32/32 | 32/32 | 32/32 | 32/32 |
| section | e5 | 32/32 | 32/32 | 32/32 | 32/32 | 32/32 | 32/32 |
| item | bm25 | 14/32 | 19/32 | 14/32 | 14/32 | 19/32 | 14/32 |
| item | bge-m3 | 28/32 | 31/32 | 27/32 | 28/32 | 30/32 | 25/32 |
| item | e5 | 31/32 | 32/32 | 30/32 | 31/32 | 32/32 | 30/32 |
| item_title | bm25 | 18/32 | 19/32 | 18/32 | 18/32 | 19/32 | 18/32 |
| item_title | bge-m3 | 31/32 | 31/32 | 31/32 | 31/32 | 30/32 | 31/32 |
| item_title | e5 | 32/32 | 32/32 | 31/32 | 32/32 | 32/32 | 31/32 |

## Recall at a budget of 500 characters by kind (long CVs)

| Strategy | Retriever | direct | synonym | education | years |
|---|---|---:|---:|---:|---:|
| fixed40 | bm25 | 24/24 | 7/24 | 4/24 | 23/24 |
| fixed40 | bge-m3 | 24/24 | 22/24 | 24/24 | 21/24 |
| fixed40 | e5 | 24/24 | 23/24 | 23/24 | 22/24 |
| fixed100 | bm25 | 24/24 | 8/24 | 4/24 | 22/24 |
| fixed100 | bge-m3 | 24/24 | 20/24 | 24/24 | 22/24 |
| fixed100 | e5 | 23/24 | 23/24 | 24/24 | 20/24 |
| section | bm25 | 24/24 | 9/24 | 4/24 | 22/24 |
| section | bge-m3 | 24/24 | 24/24 | 24/24 | 24/24 |
| section | e5 | 24/24 | 24/24 | 24/24 | 24/24 |
| item | bm25 | 24/24 | 6/24 | 4/24 | 13/24 |
| item | bge-m3 | 24/24 | 21/24 | 24/24 | 14/24 |
| item | e5 | 24/24 | 24/24 | 24/24 | 21/24 |
| item_title | bm25 | 24/24 | 6/24 | 4/24 | 21/24 |
| item_title | bge-m3 | 24/24 | 21/24 | 24/24 | 23/24 |
| item_title | e5 | 24/24 | 23/24 | 24/24 | 24/24 |

## Requirements with no evidence (long CVs)

| Strategy | Retriever | Absent cells passing the cut-off | Cells where nothing was found |
|---|---|---:|---:|
| fixed40 | bm25 | 0/24 | 24/24 |
| fixed40 | bge-m3 | 21/24 | 0/24 |
| fixed40 | e5 | 16/24 | 0/24 |
| fixed100 | bm25 | 0/24 | 24/24 |
| fixed100 | bge-m3 | 21/24 | 0/24 |
| fixed100 | e5 | 18/24 | 0/24 |
| section | bm25 | 0/24 | 24/24 |
| section | bge-m3 | 23/24 | 0/24 |
| section | e5 | 22/24 | 0/24 |
| item | bm25 | 0/24 | 24/24 |
| item | bge-m3 | 19/24 | 0/24 |
| item | e5 | 22/24 | 0/24 |
| item_title | bm25 | 0/24 | 24/24 |
| item_title | bge-m3 | 23/24 | 0/24 |
| item_title | e5 | 22/24 | 0/24 |

## How the headings parted the shapes

| Shape | CVs | Parts found (mean) | With an experience part | With no part at all |
|---|---:|---:|---:|---:|
| standard | 8 | 4.0 | 8 | 0 |
| noisy | 8 | 0.0 | 0 | 8 |
| mixed | 8 | 5.0 | 8 | 0 |
| long standard | 8 | 4.0 | 8 | 0 |
| long noisy | 8 | 0.0 | 0 | 8 |
| long mixed | 8 | 5.0 | 8 | 0 |

## Reading

- At the same prompt size a line with its job's heading (`item_title`) found with `multilingual-e5-small` is the best cut: evidence recall 0.96 in about 290 characters and 0.99 in about 550 of a CV of 2441 (long CVs), against 0.82 in 343 for windows of 40 words and 1.00 only with 2298 characters, nearly the whole CV, for whole parts (`section`). `bge-m3` is a little behind on lines (0.90 and 0.96).
- The line alone (`item`) loses the dates and the employer: for a requirement of years it finds 21 of 24 with e5 and 14 with bge-m3 at 500 characters, against 24 and 23 with the heading. A heading is taken only under a heading of the CV, so in the noisy shape (no heading found in 8 of 8 CVs) `item_title` is `item`; there e5 still found 30 of 32 at k = 3.
- BM25 cannot find a requirement that the CV words otherwise: 6 to 9 of 24 synonyms and 4 of 24 degrees at 500 characters, against 20 to 24 for the embeddings. It finds the skills named as they are written (24 of 24 direct, 21 to 23 of 24 years, 13 on lines without their heading). It is the only retriever that finds nothing for a requirement with no evidence (24 of 24), but the same silence is the miss on a synonym, so it is not a test of absence.
- No cut-off separates the absent requirements for an embedding: 16 to 23 of 24 absent cells score at or above the weakest cell whose best chunk held its evidence. A retrieval step must still hand the judgement something and let it say unknown.
- Short CVs (about 800 characters) show little: three chunks of 40 or 100 words are most of the CV, so their recall of 0.97 to 1.00 is bought with the whole text. The long CVs are the same ones with eight older jobs added, a made-up length; real CVs, Turkish ones and scanned ones were not measured.
- Hierarchical retrieval (part first, then lines) was not run here; the numbers above say what it would have to beat: `item_title` with e5 at 0.99 for 550 characters.
