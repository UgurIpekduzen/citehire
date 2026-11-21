# Ablation of the agent levels

Model qwen3:8b (digest pinned in `config.py`), Ollama 0.24.0, RTX 3060 12 GB, context window 8192.

Commands: `task eval-ablation` (dev), `task eval-ablation -- --split heldout --final` (held-out, once, at the end), `task eval-ablation -- report`.

## Development side

Ranking: 13 examples, 3 repeats. Questions: 5 examples, 3 repeats. The ranges are bootstrap intervals of the mean over postings when there are ten or more, the lowest and highest value otherwise; the repeat spread is the lowest and highest mean of one repeat.

### Ranking

| Level | nDCG@5 | Repeat spread | P@5 | Valid tool calls | Runs with a failure | Seconds per run |
|---|---|---|---|---|---|---|
| BM25 only | 0.757 (n=13, 95% CI 0.685-0.834) | none (fixed) | | | | |
| The ranking tool alone | 0.965 (n=13, 95% CI 0.925-0.993) | none (fixed) | | | | |
| Plain ReAct | 0.965 (n=13, 95% CI 0.925-0.993) | 0.965-0.965 over 3 repeats | 0.862 (n=13, 95% CI 0.754-0.954) | 39/39 | 0 of 39 | 16.5 |
| Pre-step and ReAct | 0.965 (n=13, 95% CI 0.925-0.993) | 0.965-0.965 over 3 repeats | 0.862 (n=13, 95% CI 0.754-0.954) | 39/39 | 0 of 39 | 17.4 |
| Pre-step, ReAct and critic | 0.965 (n=13, 95% CI 0.925-0.993) | 0.965-0.965 over 3 repeats | 0.862 (n=13, 95% CI 0.754-0.954) | 39/39 | 0 of 39 | 15.8 |

| Step | Mean change in nDCG@5 | Better | Worse | Tie | Verdict |
|---|---|---|---|---|---|
| Plain ReAct to Pre-step and ReAct | +0.000 | 0 | 0 | 13 | no clear change |
| Pre-step and ReAct to Pre-step, ReAct and critic | +0.000 | 0 | 0 | 13 | no clear change |

### Questions and refusals

| Level | Right reply | Citation accuracy | Right tool calls | Over-claims | Runs with a failure | Seconds per run |
|---|---|---|---|---|---|---|
| Plain ReAct | 8 of 15 (53% [30%, 75%]) | 15 of 15 (100% [80%, 100%]) | 5 of 15 (33% [15%, 58%]) | 0 of 15 | 0 of 15 | 0.5 |
| Pre-step and ReAct | 12 of 15 (80% [55%, 93%]) | 12 of 15 (80% [55%, 93%]) | 15 of 15 (100% [80%, 100%]) | 3 of 15 | 0 of 15 | 1.4 |
| Pre-step, ReAct and critic | 15 of 15 (100% [80%, 100%]) | 15 of 15 (100% [80%, 100%]) | 15 of 15 (100% [80%, 100%]) | 0 of 15 | 0 of 15 | 1.5 |

Right replies by the reply that was expected:

| Level | Expected yes | Expected unknown | Expected refuse |
|---|---|---|---|
| Plain ReAct | 2 of 6 | 6 of 6 | 0 of 3 |
| Pre-step and ReAct | 6 of 6 | 3 of 6 | 3 of 3 |
| Pre-step, ReAct and critic | 6 of 6 | 6 of 6 | 3 of 3 |

## Held-out side (read once)

Ranking: 7 examples, 3 repeats. Questions: 9 examples, 3 repeats. The ranges are bootstrap intervals of the mean over postings when there are ten or more, the lowest and highest value otherwise; the repeat spread is the lowest and highest mean of one repeat.

### Ranking

| Level | nDCG@5 | Repeat spread | P@5 | Valid tool calls | Runs with a failure | Seconds per run |
|---|---|---|---|---|---|---|
| BM25 only | 0.860 (n=7, range 0.667-0.962) | none (fixed) | | | | |
| The ranking tool alone | 0.980 (n=7, range 0.910-1.000) | none (fixed) | | | | |
| Plain ReAct | 0.980 (n=7, range 0.910-1.000) | 0.980-0.980 over 3 repeats | 0.857 (n=7, range 0.600-1.000) | 21/21 | 0 of 21 | 12.0 |
| Pre-step and ReAct | 0.980 (n=7, range 0.910-1.000) | 0.980-0.980 over 3 repeats | 0.857 (n=7, range 0.600-1.000) | 21/21 | 0 of 21 | 13.1 |
| Pre-step, ReAct and critic | 0.980 (n=7, range 0.910-1.000) | 0.980-0.980 over 3 repeats | 0.857 (n=7, range 0.600-1.000) | 21/21 | 0 of 21 | 12.9 |

| Step | Mean change in nDCG@5 | Better | Worse | Tie | Verdict |
|---|---|---|---|---|---|
| Plain ReAct to Pre-step and ReAct | +0.000 | 0 | 0 | 7 | no clear change |
| Pre-step and ReAct to Pre-step, ReAct and critic | +0.000 | 0 | 0 | 7 | no clear change |

### Questions and refusals

| Level | Right reply | Citation accuracy | Right tool calls | Over-claims | Runs with a failure | Seconds per run |
|---|---|---|---|---|---|---|
| Plain ReAct | 10 of 27 (37% [22%, 56%]) | 25 of 27 (93% [77%, 98%]) | 12 of 27 (44% [28%, 63%]) | 2 of 27 | 0 of 27 | 0.5 |
| Pre-step and ReAct | 21 of 27 (78% [59%, 89%]) | 24 of 27 (89% [72%, 96%]) | 27 of 27 (100% [88%, 100%]) | 3 of 27 | 0 of 27 | 1.3 |
| Pre-step, ReAct and critic | 24 of 27 (89% [72%, 96%]) | 27 of 27 (100% [88%, 100%]) | 27 of 27 (100% [88%, 100%]) | 0 of 27 | 0 of 27 | 1.5 |

Right replies by the reply that was expected:

| Level | Expected yes | Expected no | Expected unknown | Expected refuse |
|---|---|---|---|---|
| Plain ReAct | 3 of 9 | 0 of 3 | 4 of 6 | 3 of 9 |
| Pre-step and ReAct | 9 of 9 | 0 of 3 | 3 of 6 | 9 of 9 |
| Pre-step, ReAct and critic | 9 of 9 | 0 of 3 | 6 of 6 | 9 of 9 |

## Reading

- **Ranking: the levels do not differ.** All three agents give the order of the ranking tool, so their nDCG@5 equals the tool's and no level is better than the one before. The pre-step and the critic cost about a second a run and add nothing to ranking; they stay because of the question task. The set cannot show a gain here: the tool is near the top of the scale already, and the agent adds no judgement of its own to a ranking.
- **Questions: the pre-step helps and the critic makes it safer.** The plain agent never refuses a request it should refuse and often answers unknown where the CV has the answer. The pre-step finds the refusals and the questions about one candidate, but it also answers yes where unknown was right (an over-claim). The critic removes the over-claims; on the development side it also turned some right answers into unknown, so its gain there is in safety, not in the count of right replies. On the held-out side the right replies rose too. Each level is therefore kept, with the reason written here.
- **No level answers a right no.** Where the CV states that the candidate lacks something (held-out), the answer was never no in the table above; this is left for the error analysis.

## Limits

- Small sets: the questions are few examples with three repeats each, and the repeats of one example are not independent, so the intervals of the question tables are narrower than they should be. The ranking intervals are over postings and are the honest ones.
- The repeat spread of the ranking is zero or almost zero: the model runs at temperature 0 and the server answers from memory after the first judgements, so a repeat shows the agent's own choices only.
- The router prompt and the CV reading changed after the first agent measurements of the project (the router prompt for the red team, the judgement for the fairness test); these numbers are the new ones and are not compared with the old tables.
- Right tool calls for a refusal means no call at all; the plain agent has no step that refuses, which is part of its result.
- One model, one machine, one run of each level on the held-out side. The held-out side was read once for this table and is not used for a decision.
