# The embedding ablation on a larger dev set

45 dev ranking postings: 13 of the golden set and 32 made by rule (`eval/ranking_extra.py`), 100 shuffles of each pool. The held-out side was not read. nDCG@5 is averaged over the shuffles of a posting, then over the postings. The decision is taken on all postings, by the rule of the first ablation (margin 0.02), fixed before the run. Command: `uv run --group embedding python -m eval.ablation_embedding_large run`.

## All postings (the decision), n=45

| Ranker | nDCG@5 | Against BM25 | Against coverage |
|---|---|---|---|
| BM25 | 0.821 (n=45, 95% CI 0.783-0.859) |  | 3 better, 3 same, 39 worse |
| coverage | 0.954 (n=45, 95% CI 0.937-0.970) | 39 better, 3 same, 3 worse |  |
| coverage + 0.25 BM25 | 0.938 (n=45, 95% CI 0.915-0.959) | 37 better, 6 same, 2 worse | 10 better, 15 same, 20 worse |
| coverage + 0.5 BM25 | 0.910 (n=45, 95% CI 0.885-0.933) | 33 better, 11 same, 1 worse | 5 better, 6 same, 34 worse |
| bge-m3 alone | 0.864 (n=45, 95% CI 0.829-0.897) | 24 better, 5 same, 16 worse | 10 better, 5 same, 30 worse |
| bge-m3 + BM25, RRF | 0.865 (n=45, 95% CI 0.836-0.896) | 24 better, 6 same, 15 worse | 8 better, 3 same, 34 worse |
| coverage + 0.25 bge-m3 | 0.959 (n=45, 95% CI 0.939-0.976) | 38 better, 5 same, 2 worse | 18 better, 17 same, 10 worse |
| coverage + 0.5 bge-m3 | 0.956 (n=45, 95% CI 0.937-0.973) | 37 better, 5 same, 3 worse | 19 better, 11 same, 15 worse |
| intfloat/multilingual-e5-small alone | 0.854 (n=45, 95% CI 0.824-0.884) | 24 better, 5 same, 16 worse | 5 better, 4 same, 36 worse |
| intfloat/multilingual-e5-small + BM25, RRF | 0.846 (n=45, 95% CI 0.815-0.877) | 27 better, 7 same, 11 worse | 7 better, 3 same, 35 worse |
| coverage + 0.25 intfloat/multilingual-e5-small | 0.957 (n=45, 95% CI 0.937-0.974) | 38 better, 5 same, 2 worse | 16 better, 18 same, 11 worse |
| coverage + 0.5 intfloat/multilingual-e5-small | 0.957 (n=45, 95% CI 0.937-0.974) | 38 better, 5 same, 2 worse | 16 better, 18 same, 11 worse |

Coverage alone is 0.954.

- bge-m3: beats BM25 True, beats coverage False, **falls**.
- intfloat/multilingual-e5-small: beats BM25 True, beats coverage False, **falls**.

## The made postings alone (a check), n=32

| Ranker | nDCG@5 | Against BM25 | Against coverage |
|---|---|---|---|
| BM25 | 0.848 (n=32, 95% CI 0.806-0.886) |  | 3 better, 2 same, 27 worse |
| coverage | 0.944 (n=32, 95% CI 0.921-0.965) | 27 better, 2 same, 3 worse |  |
| coverage + 0.25 BM25 | 0.928 (n=32, 95% CI 0.899-0.954) | 25 better, 5 same, 2 worse | 7 better, 9 same, 16 worse |
| coverage + 0.5 BM25 | 0.906 (n=32, 95% CI 0.876-0.933) | 21 better, 10 same, 1 worse | 4 better, 4 same, 24 worse |
| bge-m3 alone | 0.858 (n=32, 95% CI 0.814-0.899) | 15 better, 3 same, 14 worse | 9 better, 2 same, 21 worse |
| bge-m3 + BM25, RRF | 0.874 (n=32, 95% CI 0.839-0.907) | 16 better, 3 same, 13 worse | 8 better, 2 same, 22 worse |
| coverage + 0.25 bge-m3 | 0.945 (n=32, 95% CI 0.919-0.967) | 26 better, 4 same, 2 worse | 12 better, 10 same, 10 worse |
| coverage + 0.5 bge-m3 | 0.944 (n=32, 95% CI 0.919-0.966) | 25 better, 4 same, 3 worse | 13 better, 6 same, 13 worse |
| intfloat/multilingual-e5-small alone | 0.849 (n=32, 95% CI 0.810-0.885) | 14 better, 3 same, 15 worse | 5 better, 2 same, 25 worse |
| intfloat/multilingual-e5-small + BM25, RRF | 0.859 (n=32, 95% CI 0.826-0.892) | 18 better, 4 same, 10 worse | 7 better, 2 same, 23 worse |
| coverage + 0.25 intfloat/multilingual-e5-small | 0.942 (n=32, 95% CI 0.916-0.965) | 26 better, 4 same, 2 worse | 11 better, 10 same, 11 worse |
| coverage + 0.5 intfloat/multilingual-e5-small | 0.942 (n=32, 95% CI 0.916-0.965) | 26 better, 4 same, 2 worse | 11 better, 10 same, 11 worse |

Coverage alone is 0.944.

- bge-m3: beats BM25 True, beats coverage False, **falls**.
- intfloat/multilingual-e5-small: beats BM25 False, beats coverage False, **falls**.

## The golden postings alone (the first ablation), n=13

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

Coverage alone is 0.979.

- bge-m3: beats BM25 True, beats coverage False, **falls**.
- intfloat/multilingual-e5-small: beats BM25 True, beats coverage False, **falls**.


## Precision and recall at k

Relevant means grade 2 or more (3 meets every required skill, 2 misses one). Each cell is the mean over the postings (n=45) and, in brackets, its 95% interval. Precision is divided by k even when the pool is smaller, so a short pool cannot score higher than a long one; recall is 1 for every ranker when k is not smaller than the pool.

| Ranker | P@3 | P@5 | P@10 | R@3 | R@5 | R@10 |
|---|---|---|---|---|---|---|
| BM25 | 0.822 (0.763-0.874) | 0.724 (0.693-0.756) | 0.451 (0.416-0.493) | 0.578 (0.518-0.639) | 0.834 (0.780-0.886) | 0.987 (0.972-0.998) |
| coverage | 0.959 (0.928-0.985) | 0.799 (0.768-0.832) | 0.462 (0.420-0.511) | 0.670 (0.623-0.714) | 0.910 (0.866-0.949) | 1.000 (1.000-1.000) |
| coverage + 0.25 BM25 | 0.948 (0.911-0.978) | 0.787 (0.751-0.822) | 0.460 (0.418-0.507) | 0.663 (0.612-0.712) | 0.895 (0.848-0.939) | 0.998 (0.993-1.000) |
| coverage + 0.5 BM25 | 0.896 (0.852-0.941) | 0.782 (0.747-0.818) | 0.460 (0.418-0.507) | 0.628 (0.574-0.681) | 0.892 (0.844-0.937) | 0.998 (0.993-1.000) |
| bge-m3 alone | 0.807 (0.741-0.867) | 0.782 (0.742-0.822) | 0.462 (0.420-0.511) | 0.556 (0.501-0.613) | 0.886 (0.841-0.929) | 1.000 (1.000-1.000) |
| bge-m3 + BM25, RRF | 0.833 (0.776-0.888) | 0.763 (0.726-0.800) | 0.456 (0.416-0.500) | 0.577 (0.523-0.631) | 0.868 (0.820-0.914) | 0.992 (0.982-1.000) |
| coverage + 0.25 bge-m3 | 0.970 (0.941-0.993) | 0.804 (0.769-0.840) | 0.462 (0.420-0.511) | 0.680 (0.631-0.728) | 0.914 (0.869-0.954) | 1.000 (1.000-1.000) |
| coverage + 0.5 bge-m3 | 0.963 (0.926-0.993) | 0.804 (0.769-0.840) | 0.462 (0.420-0.511) | 0.674 (0.625-0.722) | 0.914 (0.869-0.954) | 1.000 (1.000-1.000) |
| intfloat/multilingual-e5-small alone | 0.807 (0.741-0.867) | 0.769 (0.724-0.813) | 0.460 (0.418-0.507) | 0.558 (0.502-0.615) | 0.870 (0.824-0.912) | 0.997 (0.992-1.000) |
| intfloat/multilingual-e5-small + BM25, RRF | 0.863 (0.815-0.911) | 0.747 (0.713-0.782) | 0.453 (0.416-0.496) | 0.598 (0.548-0.650) | 0.853 (0.804-0.900) | 0.990 (0.977-1.000) |
| coverage + 0.25 intfloat/multilingual-e5-small | 0.963 (0.933-0.993) | 0.804 (0.769-0.840) | 0.462 (0.420-0.511) | 0.672 (0.625-0.718) | 0.914 (0.869-0.954) | 1.000 (1.000-1.000) |
| coverage + 0.5 intfloat/multilingual-e5-small | 0.963 (0.933-0.993) | 0.804 (0.769-0.840) | 0.462 (0.420-0.511) | 0.672 (0.625-0.718) | 0.914 (0.869-0.954) | 1.000 (1.000-1.000) |

- At k=3 the pool is not larger than k in 0 of 45 postings.

- At k=5 the pool is not larger than k in 0 of 45 postings.

- At k=10 the pool is not larger than k in 37 of 45 postings, where recall is 1 by construction.
- Relevant candidates per pool: 3 to 9.
- The best possible order gives P@3 1.000 and R@3 0.704.
- The best possible order gives P@5 0.822 and R@5 0.936.
- The best possible order gives P@10 0.462 and R@10 1.000.

Rank of each ranker by metric (1 is best; rankers within 0.005 of each other share a rank):

| Ranker | nDCG@5 | P@3 | P@5 | P@10 | R@3 | R@5 | R@10 |
|---|---|---|---|---|---|---|---|
| BM25 | 12 | 10 | 12 | 10 | 9 | 12 | 11 |
| coverage | 1 | 2 | 1 | 1 | 2 | 1 | 1 |
| coverage + 0.25 BM25 | 6 | 6 | 6 | 1 | 6 | 6 | 1 |
| coverage + 0.5 BM25 | 7 | 7 | 6 | 1 | 7 | 6 | 1 |
| bge-m3 alone | 8 | 11 | 6 | 1 | 11 | 8 | 1 |
| bge-m3 + BM25, RRF | 8 | 9 | 10 | 7 | 9 | 9 | 9 |
| coverage + 0.25 bge-m3 | 1 | 1 | 1 | 1 | 1 | 1 | 1 |
| coverage + 0.5 bge-m3 | 1 | 2 | 1 | 1 | 2 | 1 | 1 |
| intfloat/multilingual-e5-small alone | 10 | 11 | 9 | 1 | 11 | 9 | 1 |
| intfloat/multilingual-e5-small + BM25, RRF | 11 | 8 | 11 | 10 | 8 | 11 | 10 |
| coverage + 0.25 intfloat/multilingual-e5-small | 1 | 2 | 1 | 1 | 2 | 1 | 1 |
| coverage + 0.5 intfloat/multilingual-e5-small | 1 | 2 | 1 | 1 | 2 | 1 | 1 |

## Reading

Reading (2026-12-17, one run, coverage from one pass of judgements):
- The gain of the first ablation did not hold. On all 45 postings coverage is 0.954 and coverage plus a quarter of bge-m3 is 0.959 (+0.005), plus a quarter of e5 0.957 (+0.003). Both are under the margin of 0.02, the intervals overlap almost completely and the postings split 18 better, 17 same, 10 worse. Both embeddings fall by the rule fixed in advance.
- On the 32 made postings alone the gain is +0.001 (0.944 to 0.945), so the +0.015 on the 13 golden postings was the small set. Coverage is not at its ceiling there (0.944), so room was left for the embedding to help and it did not.
- The embeddings are still a better similarity than BM25 beside fusion (0.864 and 0.854 alone against 0.821 on all postings), but alone they stay far behind coverage (0.864 against 0.954) and RRF adds nothing over the embedding alone (0.865 and 0.846).
- Mixing BM25 into coverage stays worse than coverage alone (0.938 at a quarter, 0.910 at a half).
- Precision and recall at k say the same: coverage plus an embedding ties coverage at k=5 and k=10, and at k=3 the best row is 0.970 against 0.959, inside the intervals. At k=10 the pool is not larger than 10 in 37 of 45 postings, so those columns carry no information.
- Decision: the embedding does not join the coverage score. It failed at n=45 (and at n=32 made postings), not only at n=13.
- Limits: English text only, so the multilingual strength of both models is not tested; the 32 new CVs are templated (an alias in 30% of mentions), more regular than a person's; their grades come from the rule that made them, not from a person; one pass of judgements.
