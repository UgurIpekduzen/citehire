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

## Time

- bge-m3: 153 texts embedded in 25.9 s (0.17 s a text).
- intfloat/multilingual-e5-small: 153 texts embedded in 1.4 s (0.01 s a text).

Brute-force cosine search over random 1024-dimension vectors, one query:

| Vectors | Seconds |
|---|---|
| 10 | 0.0003 |
| 100 | 0.0001 |
| 1000 | 0.0021 |
| 10000 | 0.0038 |
| 100000 | 0.0503 |

The dev pools hold 6 to 14 CVs.

## Decision (rule fixed before the first run)

An embedding stays only if alone or fused it beats BM25 by 0.02 of nDCG@5 and, with coverage at some share, beats coverage alone by 0.02.

- bge-m3: beats BM25 True, beats coverage False, **falls**.
- intfloat/multilingual-e5-small: beats BM25 True, beats coverage False, **falls**.

## Reading

- Both embeddings are a better similarity than BM25 on this set (0.87-0.88 against 0.76; better on 9-10 of 13 postings, worse on 1-2). That is the reason to measure them, and it holds.
- RRF is worse than the embedding alone for both models (0.81-0.85 against 0.87-0.88): fusing with BM25 pulls the order toward the weaker voice. RRF falls without any margin question.
- Beside the requirement judgement the gain is small. Coverage alone is 0.979; adding a quarter of the embedding's cosine gives 0.993-0.994, better on 5-6 postings and worse on none. That is 0.014-0.015 of nDCG@5, under the margin of 0.02 fixed in advance, and the intervals overlap (coverage 0.958-0.995 against 0.982-1.000). The rule therefore says the embeddings fall; the direction is consistent, the size is not shown to be real at n=13 with the tool this close to its ceiling.
- A vector store is not needed: a brute-force search over 100,000 vectors takes 0.05 s, and a pool is far smaller.
- Mixing BM25 into coverage stays worse than coverage alone (0.964 at a quarter, 0.919 at a half), as chosen in the first ranking trial.

## Limits

- Dev side only, a small set (13 postings, pools of about ten); the intervals are wide and a difference under the margin is noise.
- English text only (the v1 language decision); bge-m3 and e5 are multilingual, so this does not test what they were built for.
- bge-m3 ran on the CPU: on the GPU the server returned NaN (HTTP 500) for 24 of the 153 texts, short ones after long ones, on 2026-11-19; the times of the two models are for the CPU.
- The vector stores (Chroma, sqlite-vec) were not run: brute force was timed, so the store is judged by whether it is needed at all.
- The coverage scores come from one pass of model judgements; the extraction can differ from run to run.
