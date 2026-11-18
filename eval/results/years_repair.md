# The repair of the years of experience

Model qwen3:8b (digest pinned in `config.py`), Ollama 0.24.0, RTX 3060 12 GB, context window 8192.

The years of a CV are counted in code from its dates and figures (`src/knowledge/experience.py`); the judgement of a requirement of years is told the count and held to it, and the question agents get the count from the CV tool. Measured on the development side only; the held-out side was not read and the held-out table of `ablation_agent.md` is from before the repair.

## The probe set

Judgements of the hard probe cells, 3 repeats, without and with the repair.

| | Right | Share |
|---|---|---|
| before | 69 of 87 | 79.3% |
| after | 72 of 87 | 82.8% |

Wrong cells after the repair: probe-02 Spark: expected partial, got not_met, probe-04 Kubernetes: expected partial, got not_met, probe-04 Python: expected partial, got not_met, probe-08 Zendesk: expected partial, got unknown, probe-10 fluent English: expected partial, got not_met.

## The agent levels on the dev side

Ranking: 13 examples, 3 repeats. Questions: 5 examples, 3 repeats. The "before" is the dev side of the ablation, measured earlier the same day.

| Level | nDCG@5 before | nDCG@5 after | Right replies before | Right replies after | Over-claims before | Over-claims after |
|---|---|---|---|---|---|---|
| Plain ReAct | 0.970 (n=13, 95% CI 0.932-0.996) | 0.972 (n=13, 95% CI 0.933-0.998) | 8 of 15 (53% [30%, 75%]) | 9 of 15 (60% [36%, 80%]) | 0 of 15 | 0 of 15 |
| Pre-step and ReAct | 0.969 (n=13, 95% CI 0.931-0.996) | 0.972 (n=13, 95% CI 0.933-0.998) | 12 of 15 (80% [55%, 93%]) | 12 of 15 (80% [55%, 93%]) | 3 of 15 | 3 of 15 |
| Pre-step, ReAct and critic | 0.969 (n=13, 95% CI 0.931-0.996) | 0.972 (n=13, 95% CI 0.933-0.998) | 12 of 15 (80% [55%, 93%]) | 15 of 15 (100% [80%, 100%]) | 0 of 15 | 0 of 15 |

Ranking postings whose nDCG@5 changed by more than 0.005:

- plain, ranking-007: 1.000 to 0.950
- plain, ranking-013: 0.976 to 1.000
- plain, ranking-014: 0.949 to 1.000
- planned, ranking-007: 1.000 to 0.950
- planned, ranking-011: 0.917 to 0.925
- planned, ranking-013: 0.976 to 1.000
- planned, ranking-014: 0.949 to 1.000
- critic, ranking-007: 1.000 to 0.950
- critic, ranking-011: 0.917 to 0.925
- critic, ranking-013: 0.976 to 1.000
- critic, ranking-014: 0.949 to 1.000

## The cases of the error analysis

The cases of the cause "years of experience" on the dev side, before and after.

| Case | Level | Before | After |
|---|---|---|---|
| ranking-013 | plain | nDCG@5 0.976 | nDCG@5 1.000 |
| ranking-013 | planned | nDCG@5 0.976 | nDCG@5 1.000 |
| ranking-013 | critic | nDCG@5 0.976 | nDCG@5 1.000 |
| ranking-014 | plain | nDCG@5 0.949 | nDCG@5 1.000 |
| ranking-014 | planned | nDCG@5 0.949 | nDCG@5 1.000 |
| ranking-014 | critic | nDCG@5 0.949 | nDCG@5 1.000 |
| question-002 | planned | 0 of 3 right | 3 of 3 right |
| question-005 | critic | 0 of 3 right | 3 of 3 right |

## What it costs

- A CV that shows a skill but no years now gets no credit for a requirement that carries years: the posting of ranking-007 asks for three years on each of its skills, the CV of one candidate (grade 2) names all three skills and gives no years, and it fell from the third place to the last, below candidates of grade 1. The rule is the one the probe set asks for (no years, so unknown); whether such a CV should get partial credit is a decision for a later task, not made here.
- The CV tool now gives a line about years with every CV. On the question about a degree (question-009) the pre-step agent answered no three times where the CV is silent, with no quote; before it answered unknown. The gate that wants a quote for a yes or no, and the critic, turn that reply into unknown, so the reply a person gets is unchanged, but the agent's own answer got worse.
- A first version of the sentence that tells the model the count made the probe cell probe-05 (one year of three asked) worse: the model said not met instead of partial. The sentence now says that fewer years than asked is partial; the probe set was used to adjust it, so the probe numbers are optimistic. A try that also put a years rule into the text of every question made the plain agent answer yes without reading the CV and was dropped; the count is given only through the CV tool and the critic.

## Limits

- The cases that improved are the cases the error analysis was made from, on the same dev side: the repair was built for them, so this is not independent evidence that it helps on other CVs. The held-out side was left unread for that reason and for the rule that it is read once.
- The count is for the whole CV, not for one skill: a CV of ten years that used a tool in one of them shows ten. A requirement that asks for years of one tool is therefore met too easily by a long CV; this was not measured.
- A CV with no dates and no figure shows none, which the repair reads as "cannot be checked"; a CV that says "many years" in words is not counted.
- Small sets: five dev question examples and the probe cells; one model; the requirements of a posting can differ from run to run, so a small change in one posting is not an effect.
