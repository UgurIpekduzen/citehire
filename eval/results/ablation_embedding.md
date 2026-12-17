# Ablation of the embedding and the vector store

Dev side, 13 ranking postings, 100 shuffles of each pool (the golden set lists candidates best first; the order is shuffled so that ties do not favour it). nDCG@5 is averaged over the shuffles of a posting, then over the postings. The held-out side was not read. Command: `uv run --group embedding python -m eval.ablation_embedding run`.

| Ranker | nDCG@5 | Against BM25 | Against coverage |
|---|---|---|---|
| BM25 | 0.757 (n=13, 95% CI 0.685-0.834) |  | 0 better, 1 same, 12 worse |
| coverage | 0.979 (n=13, 95% CI 0.958-0.995) | 12 better, 1 same, 0 worse |  |
| coverage + 0.25 BM25 | 0.964 (n=13, 95% CI 0.921-0.996) | 12 better, 1 same, 0 worse | 3 better, 6 same, 4 worse |
| coverage + 0.5 BM25 | 0.919 (n=13, 95% CI 0.873-0.961) | 12 better, 1 same, 0 worse | 1 better, 2 same, 10 worse |
| bge-m3 alone | 0.879 (n=13, 95% CI 0.828-0.930) | 9 better, 2 same, 2 worse | 1 better, 3 same, 9 worse |
| bge-m3 + BM25, RRF | 0.845 (n=13, 95% CI 0.786-0.903) | 8 better, 3 same, 2 worse | 0 better, 1 same, 12 worse |
| coverage + 0.25 bge-m3 | 0.994 (n=13, 95% CI 0.982-1.000) | 12 better, 1 same, 0 worse | 6 better, 7 same, 0 worse |
| coverage + 0.5 bge-m3 | 0.986 (n=13, 95% CI 0.968-0.999) | 12 better, 1 same, 0 worse | 6 better, 5 same, 2 worse |
| intfloat/multilingual-e5-small alone | 0.868 (n=13, 95% CI 0.820-0.914) | 10 better, 2 same, 1 worse | 0 better, 2 same, 11 worse |
| intfloat/multilingual-e5-small + BM25, RRF | 0.814 (n=13, 95% CI 0.748-0.878) | 9 better, 3 same, 1 worse | 0 better, 1 same, 12 worse |
| coverage + 0.25 intfloat/multilingual-e5-small | 0.993 (n=13, 95% CI 0.982-1.000) | 12 better, 1 same, 0 worse | 5 better, 8 same, 0 worse |
| coverage + 0.5 intfloat/multilingual-e5-small | 0.993 (n=13, 95% CI 0.982-1.000) | 12 better, 1 same, 0 worse | 5 better, 8 same, 0 worse |

## Precision and recall at k

Relevant means grade 2 or more (3 meets every required skill, 2 misses one). Each cell is the mean over the postings (n=13) and, in brackets, its 95% interval. Precision is divided by k even when the pool is smaller, so a short pool cannot score higher than a long one; recall is 1 for every ranker when k is not smaller than the pool.

| Ranker | P@3 | P@5 | P@10 | R@3 | R@5 | R@10 |
|---|---|---|---|---|---|---|
| BM25 | 0.821 (0.692-0.923) | 0.754 (0.692-0.815) | 0.577 (0.462-0.685) | 0.482 (0.335-0.647) | 0.694 (0.576-0.818) | 0.954 (0.911-0.990) |
| coverage | 0.949 (0.872-1.000) | 0.857 (0.755-0.949) | 0.615 (0.485-0.738) | 0.539 (0.427-0.673) | 0.761 (0.668-0.858) | 1.000 (1.000-1.000) |
| coverage + 0.25 BM25 | 0.974 (0.923-1.000) | 0.846 (0.754-0.938) | 0.608 (0.485-0.731) | 0.565 (0.434-0.712) | 0.753 (0.659-0.852) | 0.991 (0.974-1.000) |
| coverage + 0.5 BM25 | 0.923 (0.846-1.000) | 0.831 (0.738-0.923) | 0.608 (0.485-0.731) | 0.539 (0.404-0.691) | 0.742 (0.645-0.845) | 0.991 (0.974-1.000) |
| bge-m3 alone | 0.949 (0.846-1.000) | 0.877 (0.785-0.969) | 0.615 (0.485-0.738) | 0.539 (0.410-0.689) | 0.779 (0.682-0.879) | 1.000 (1.000-1.000) |
| bge-m3 + BM25, RRF | 0.974 (0.923-1.000) | 0.831 (0.738-0.923) | 0.592 (0.477-0.700) | 0.565 (0.434-0.712) | 0.742 (0.645-0.845) | 0.973 (0.946-1.000) |
| coverage + 0.25 bge-m3 | 0.974 (0.923-1.000) | 0.877 (0.785-0.969) | 0.615 (0.485-0.738) | 0.565 (0.434-0.712) | 0.779 (0.682-0.879) | 1.000 (1.000-1.000) |
| coverage + 0.5 bge-m3 | 0.974 (0.923-1.000) | 0.877 (0.785-0.969) | 0.615 (0.485-0.738) | 0.565 (0.434-0.712) | 0.779 (0.682-0.879) | 1.000 (1.000-1.000) |
| intfloat/multilingual-e5-small alone | 0.974 (0.923-1.000) | 0.877 (0.785-0.969) | 0.608 (0.485-0.731) | 0.565 (0.434-0.712) | 0.779 (0.682-0.879) | 0.990 (0.971-1.000) |
| intfloat/multilingual-e5-small + BM25, RRF | 0.962 (0.885-1.000) | 0.800 (0.723-0.892) | 0.585 (0.469-0.692) | 0.552 (0.425-0.699) | 0.722 (0.618-0.834) | 0.965 (0.922-1.000) |
| coverage + 0.25 intfloat/multilingual-e5-small | 0.949 (0.872-1.000) | 0.877 (0.785-0.969) | 0.615 (0.485-0.738) | 0.539 (0.427-0.673) | 0.779 (0.682-0.879) | 1.000 (1.000-1.000) |
| coverage + 0.5 intfloat/multilingual-e5-small | 0.949 (0.872-1.000) | 0.877 (0.785-0.969) | 0.615 (0.485-0.738) | 0.539 (0.427-0.673) | 0.779 (0.682-0.879) | 1.000 (1.000-1.000) |

- At k=3 the pool is not larger than k in 0 of 13 postings.

- At k=5 the pool is not larger than k in 0 of 13 postings.

- At k=10 the pool is not larger than k in 5 of 13 postings, where recall is 1 by construction.
- Relevant candidates per pool: 3 to 9.
- The best possible order gives P@3 1.000 and R@3 0.591.
- The best possible order gives P@5 0.877 and R@5 0.779.
- The best possible order gives P@10 0.615 and R@10 1.000.

Rank of each ranker by metric (1 is best; rankers within 0.005 of each other share a rank):

| Ranker | nDCG@5 | P@3 | P@5 | P@10 | R@3 | R@5 | R@10 |
|---|---|---|---|---|---|---|---|
| BM25 | 12 | 12 | 12 | 12 | 12 | 12 | 12 |
| coverage | 5 | 7 | 7 | 1 | 7 | 7 | 1 |
| coverage + 0.25 BM25 | 6 | 1 | 8 | 7 | 1 | 8 | 7 |
| coverage + 0.5 BM25 | 7 | 11 | 9 | 7 | 7 | 9 | 7 |
| bge-m3 alone | 8 | 7 | 1 | 1 | 7 | 1 | 1 |
| bge-m3 + BM25, RRF | 10 | 1 | 9 | 10 | 1 | 9 | 10 |
| coverage + 0.25 bge-m3 | 1 | 1 | 1 | 1 | 1 | 1 | 1 |
| coverage + 0.5 bge-m3 | 4 | 1 | 1 | 1 | 1 | 1 | 1 |
| intfloat/multilingual-e5-small alone | 9 | 1 | 1 | 7 | 1 | 1 | 7 |
| intfloat/multilingual-e5-small + BM25, RRF | 11 | 6 | 11 | 11 | 6 | 11 | 11 |
| coverage + 0.25 intfloat/multilingual-e5-small | 1 | 7 | 1 | 1 | 7 | 1 | 1 |
| coverage + 0.5 intfloat/multilingual-e5-small | 1 | 7 | 1 | 1 | 7 | 1 | 1 |

## Time

- bge-m3: 153 texts embedded in 30.6 s (0.20 s a text).
- intfloat/multilingual-e5-small: 153 texts embedded in 1.8 s (0.01 s a text).

Brute-force cosine search over random 1024-dimension vectors, one query:

| Vectors | Seconds |
|---|---|
| 10 | 0.0000 |
| 100 | 0.0001 |
| 1000 | 0.0061 |
| 10000 | 0.0074 |
| 100000 | 0.0496 |

The dev pools hold 6 to 14 CVs.

## Decision (rule fixed before the first run)

An embedding stays only if alone or fused it beats BM25 by 0.02 of nDCG@5 and, with coverage at some share, beats coverage alone by 0.02.

- bge-m3: beats BM25 True, beats coverage False, **falls**.
- intfloat/multilingual-e5-small: beats BM25 True, beats coverage False, **falls**.

## Reading

- Both embeddings are a better similarity than BM25 on this set (0.87-0.88 against 0.76; better on 9-10 of 13 postings, worse on 1-2). That is the reason to measure them, and it holds.
- RRF is worse than the embedding alone for both models (0.81-0.85 against 0.87-0.88): fusing with BM25 pulls the order toward the weaker voice. RRF falls without any margin question.
- Beside the requirement judgement the gain is small. Coverage alone is 0.979; adding a quarter of the embedding's cosine gives 0.993-0.994, better on 5-6 postings and worse on none. That is 0.014-0.015 of nDCG@5, under the margin of 0.02 fixed in advance, and the intervals overlap (coverage 0.958-0.995 against 0.982-1.000). The rule therefore says the embeddings fall; the direction is consistent, the size is not shown to be real at n=13 with the tool this close to its ceiling.
- Precision and recall at k say the same as nDCG@5 about BM25 (last on every metric) and almost nothing about the rest: every interval of the non-BM25 rankers overlaps, at n=13 and at k=3, 5 and 10. The best possible order scores only P@5 0.877 and P@10 0.615 here, because pools hold 3 to 9 relevant candidates and five of 13 are not larger than 10; at those cut-offs the embeddings and the coverage plus embedding rows sit at that ceiling, so there is nothing left to tell them apart.
- Where the metrics decide differently from nDCG@5: the embedding alone reaches the ceiling on P@5 and R@5 (0.877 and 0.779) while coverage stays under it (0.857 and 0.761), yet the embedding is eighth on nDCG@5 (0.879 against 0.979). It finds the set of relevant candidates but puts grade 3 behind grade 2 more often, and coverage misses a relevant candidate from the top five in some pool but orders the grades better. P@k and R@k count a candidate as relevant or not, so they cannot see the order inside the set. The RRF rows at k=3 (rank 1 on P@3, tenth on nDCG@5) are the same effect. P@k and R@k at one k order the rankers alike, because the number of relevant candidates in a pool does not depend on the ranker.
- So the decision stays on nDCG@5, as fixed before the first run: it is the only one of the three that reads the order and the grades, and the only one in which the two embeddings fall behind coverage. The decision does not change with the new metrics (coverage + 0.25 bge-m3 is at the ceiling or first on every one, by less than the intervals).
- A vector store is not needed: a brute-force search over 100,000 vectors takes 0.05 s, and a pool is far smaller.
- Mixing BM25 into coverage stays worse than coverage alone (0.964 at a quarter, 0.919 at a half), as chosen in the first ranking trial.

## Limits

- Dev side only, a small set (13 postings, pools of about ten); the intervals are wide and a difference under the margin is noise.
- English text only (the v1 language decision); bge-m3 and e5 are multilingual, so this does not test what they were built for.
- bge-m3 ran on the CPU: on the GPU the server returned NaN (HTTP 500) for 24 of the 153 texts, short ones after long ones, on 2026-11-19; the times of the two models are for the CPU.
- The vector stores (Chroma, sqlite-vec) were not run: brute force was timed, so the store is judged by whether it is needed at all.
- The coverage scores come from one pass of model judgements; the extraction can differ from run to run.
