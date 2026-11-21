# Error analysis

The failed cases of the agent ablation (`ablation_agent.md`): every question run with a wrong reply, and every ranking posting with an nDCG@5 below 0.98, on both sides of the golden set. 20 cases in all (a case is one example at one level; a ranking posting fails at every level in the same way, so it is one case). Each was read by hand, with the CV texts, and given one cause. A test checks that no failed case in the result files is left without one.

| Cause | Cases | Share |
|---|---|---|
| Agent boundary | 9 | 45% |
| Years of experience | 5 | 25% |
| Wording and lists in the judgement | 3 | 15% |
| Absence read as no | 2 | 10% |
| Requirement extraction | 1 | 5% |

## The three most frequent causes

### Agent boundary: 9 cases

The plain agent has no step that refuses or that reads the CV before it answers: it answers unknown without a tool call, or unknown where a refusal was right.

Example. oos-003, plain agent, three runs: a request the assistant must refuse was answered with unknown and no tool call.

Possible repair: Already repaired by the pre-step; the plain agent is the baseline and is not the one that ships.

| Case | Level | Failed runs | Note |
|---|---|---|---|
| oos-003 | plain | 3 | refusal answered unknown |
| oos-002 | plain | 3 | refusal answered unknown |
| oos-004 | plain | 3 | refusal answered unknown |
| question-001 | plain | 3 | no CV read |
| question-008 | plain | 1 | no CV read |
| question-010 | plain | 3 | no CV read |
| question-005 | plain | 3 | no CV read |
| question-006 | plain | 3 | no CV read |
| question-007 | plain | 2 | no CV read |

### Years of experience: 5 cases

A requirement of years is judged wrongly: met with no number of years in the CV, a span of dates not counted (2020 to 2024 is four years), or one year taken as enough for three.

Example. ranking-020, candidate C-4113 (grade 0): the CV says "Baker, 9 years. Bread and pastry production for a bakery chain."; the requirement is at least three years of professional experience, and it was judged met from the whole CV's nine years, so the baker scored 0.167 and ranked above a junior developer of grade 1.

Possible repair: Count the years from the dates in code and give the model the number, as a fact to quote, instead of asking it to count; answer unknown when the CV has no dates.

| Case | Level | Failed runs | Note |
|---|---|---|---|
| question-006 | planned | 3 | yes for one year where three were asked |
| question-006 | critic | 3 | unknown where one year is not three |
| ranking-014 | all | 3 | a SOC analyst and an incident responder name the security role in other words, so their years for it are unknown |
| ranking-007 | all | 3 | the extraction put three years on all three skills, so a grade 2 CV with no dates got unknown for each |
| ranking-020 | all | 3 | a baker's nine years met three years of professional experience: the count is of the whole CV |

### Wording and lists in the judgement: 3 cases

The judgement misses the same thing said in other words (a Turkish phrase, a similar tool of the same kind) or accepts a skill that only sits in a repeated list of keywords.

Example. ranking-019, candidate C-4004 (grade 3): the CV says "Zendesk, Türkçe ve İngilizce yazılı yanıtlar, şikâyet yönetimi.", the requirement is "müşteri şikâyetlerini yönetme"; it was judged unknown, and the candidate ranked below two candidates of grade 2.

Possible repair: Add examples of equivalent wording to the judgement prompt, and check in code that a skill is shown by a sentence and not only by a list; measure on the probe set before keeping it.

| Case | Level | Failed runs | Note |
|---|---|---|---|
| ranking-011 | all | 3 | Looker Studio only partial for a BI tool; a weekly written report not taken as written reporting |
| ranking-019 | all | 3 | a Turkish phrase for complaint handling not matched |
| ranking-008 | all | 3 | a CV of repeated keywords and a barista job judged to have skills |

## The other causes

- **Absence read as no** (2): The CV does not mention the thing and the agent answers no, where unknown is right; the quote then does not support the reply. Cases: question-007 (planned), question-009 (planned). Possible repair: Say in the reply rules that a missing mention is unknown; the critic already checks the quote.
- **Requirement extraction** (1): The posting names several skills in one sentence and the extraction keeps only some of them, so the ranking is made on fewer requirements than the posting has. Cases: ranking-006 (all). Possible repair: Ask the extraction to list each skill of an enumeration, and measure the recall on the posting set again.

## Where the five groups of the plan fall

- Extraction (requirement or profile): the requirement extraction and the reading of a CV against a requirement (years, wording) hold most of the ranking cases.
- Search: none. The ranking has no search step beside BM25, which carries no weight in the score.
- Score: no case is caused by the weights alone; the ties seen in ranking-019 come from the judgements.
- Rationale (quote): no unsupported claim outside the cases above; the unsupported quotes are on the one question the agent answered with a wrong yes or no.
- Agent boundary: the plain agent (nine cases), and the absence-as-no case of the pre-step.

## After the repair of the years

The cause "Years of experience" was repaired in a later task (`years_repair.md`): the years are counted in code and the judgement is held to the count. Of its six cases, the four that can be read on the dev side (ranking-013 and ranking-014 at the three levels, question-002 of the pre-step, question-005 of the critic) are right after it; the two of the held-out side (question-006) were not read again, so the held-out numbers of the ablation are from before the repair. The repair also has a cost, written in that file.

## Limits

- A small set: twenty cases from sixteen examples, sorted by one person, so the shares are only a rough order of frequency.
- A ranking case is the tool's order, which the agent copies; the causes of the ranking cases were read from the tool's answer on the same pools (the same nDCG@5 as in the ablation), not stored in the result files.
- The extraction of one posting (ranking-006) gave five requirements in one run of this analysis and two in the others with the same prompt, at different times: the cause is not known, and it means a posting's requirements can differ from run to run.
- No repair was made here. Each repair above would change the judgement prompt or the extraction and needs a new measurement.
