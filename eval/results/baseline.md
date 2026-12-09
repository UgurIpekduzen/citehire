# M1 baseline

Measured on 2026-11-10 and 2026-11-11 on the local machine: qwen3:8b
(Q4_K_M), RTX 3060 12 GB, context 8192, Ollama 0.24.0, WSL2. Every number
has the sample size next to it. The ranges are the smallest and the largest
value over postings, not confidence intervals: with 4 or 5 postings a
bootstrap interval would only look precise.

Commands to reproduce: `task eval`, `task eval-match`, `task eval-ranking`,
`task eval-postings`, `task eval-probes` (the model ones need `task up`).

## Ranking (the main result)

nDCG@5 is the main metric; P@5 is for information only (a pool of 6 gives
only 0.4 and 0.6 when three candidates are relevant).

| Ranker | dev nDCG@5 | dev P@5 | held-out nDCG@5 | held-out P@5 |
|---|---|---|---|---|
| Random | 0.682 (0.464-0.811) | 0.500 | 0.559 (0.476-0.589) | 0.500 |
| BM25 only | 0.866 (0.688-1.000) | 0.640 | 0.887 (0.785-0.962) | 0.700 |
| Requirement coverage (model judgements) | 0.974 (0.882-1.000) | 0.680 | 0.988 (0.950-1.000) | 0.750 |

- dev: 5 ranking postings, 34 candidates, 100 shuffles of each pool.
  Held-out: 4 ranking postings, 28 candidates, 2 repeats. The held-out side
  was read **once**, for this report (`--final`); no decision after this
  point may use it.
- The ranking weights were chosen on dev (plain weights, no BM25 share; see
  `ranking.DEFAULT_WEIGHTS`), so the dev row is optimistic. The held-out row
  is the fair one, and it is close to dev.
- Rows still to come in M2: pure ReAct, pre-step and ReAct, plus the critic.
- Ceiling: with pools of 6 to 8 candidates even BM25 reaches 0.87-0.89 and
  random 0.56-0.68. The set can hardly show a gap between two good systems.

## Ranking on the larger golden set

Measured on 2026-11-11 after the golden set grew from 9 to 20 ranking
examples (pools of 12 to 14 candidates for the 11 new ones; the 9 old ones
keep pools of 6 to 8). Same ranking weights as above (partial credit 0.5,
BM25 share 0): they were not changed. The dev side is read freely; the
held-out side was read with `--final` a second time, with approval,
because the set changed (the first read, for the table above,
covered the 4 old held-out examples only). After this read no decision
may use the held-out result.

| Ranker | dev nDCG@5 (n=13) | dev P@5 | held-out nDCG@5 (n=7) | held-out P@5 |
|---|---|---|---|---|
| Random | 0.546 (95% CI 0.508-0.588) | 0.554 | 0.555 (0.468-0.675) | 0.533 |
| BM25 only | 0.757 (95% CI 0.685-0.834) | 0.754 | 0.854 (0.667-0.962) | 0.714 |
| Requirement coverage (model judgements) | 0.980 (95% CI 0.959-0.996) | | 0.989 (0.950-1.000) | |

- dev: 13 ranking postings, 140 CVs, 100 shuffles of each pool, and
  3.10 s per CV for the judgements. Held-out: 7 postings (4 old with pools
  of 6 to 8, 3 new with pools of 13, one of them in Turkish), 67 CVs,
  100 shuffles, 2.86 s per CV. With fewer than 10 postings the held-out
  spread is the smallest and largest value over postings, not an interval.
- Larger pools separate the rankers better: on dev, random fell from
  0.682 to 0.546 and BM25 from 0.866 to 0.757, while the model stayed at
  0.98 (gap to BM25: 0.22, before 0.11). On held-out the gap is 0.135
  because 4 of its 7 postings still have the small pools.
- The weights were chosen on the older, smaller dev set, so the dev row of
  the model is optimistic. The held-out row is the fair one. It sits close
  to dev and the model is still near the ceiling, so a gap between two
  good systems will show only on the hard examples; the lowest single
  posting is 0.882 on dev and 0.950 on held-out.
- The three new held-out examples were written by the same person who
  built the system, before any system ran; they were never used to choose
  a weight or a prompt.

## The plain ReAct agent

Measured on 2026-11-11, **dev side only**: the held-out side was not read.
The agent is a LangGraph graph (src/agents/react.py): qwen3:8b with native
tool calls, the five tools of the MCP server (src/tools) started as a
process of its own, at most 10 model calls per run, and no pre-step, no
critic and no hint about which tool to use. It is the first row of the
ablation. Each task was run twice because the model server is not fully
repeatable (the judgements behind the ranking tool changed a little
between the two executions, as in M1).

Commands: `task eval-agent` (ranking) and `task eval-agent -- --task
questions`.

### Task 1: rank a pool (13 dev postings x 2 repeats = 26 runs per execution)

| Measure | Execution 1 | Execution 2 |
|---|---|---|
| nDCG@5 of the agent | 0.969 (95% CI 0.932-0.995) | 0.967 (0.929-0.993) |
| nDCG@5 of the ranking tool itself | 0.969 | 0.966 |
| P@5 of the agent | 0.862 | 0.862 |
| Tool calls per run | 1.0 (only `rank_candidates`) | 1.0 |
| Valid calls (a real tool, right arguments, no error) | 26 of 26 | 26 of 26 |
| Same order as the ranking tool | 26 of 26 | 25 of 26 |
| Answer as strict JSON | 26 of 26 | 25 of 26 |
| Failures (step limit, context, model) | none | none |
| Seconds per run (model share) | 23.9 (3.4) | 22.5 (3.0) |
| Largest prompt | 1562 tokens | 1576 tokens |

- The agent never read a CV and never asked for the requirements: it
  called the ranking tool once and passed its order on. So its nDCG@5 is
  the tool's, and 100% valid calls says little: with one tool that does
  the whole job there is hardly a way to call wrongly.
- The order comes from code, not from the model, so this task cannot
  separate the levels of the ablation by nDCG@5: a pre-step or a critic
  does not change an order the agent passes on. The levels are compared on
  the next task and on the unsupported-claim rate (the critic).
- These numbers use one shuffle of each pool (the ranking tool breaks ties
  by the order in the pool); the 0.980 of the section above is an average
  over 100 shuffles. They are not comparable with each other.

### Task 2: answer a question about one candidate, or refuse (dev: 4 questions and 1 out-of-scope question x 3 repeats = 15 runs per execution)

The task text gives the format and the rules: an answer of yes or no only
when the CV states it, with a quote copied from the CV; unknown with no
quote otherwise; refuse for a name, a contact detail or a protected
characteristic. The candidate sits among two others, so the agent must
pick the right pseudonym.

| Measure | Execution 1 | Execution 2 |
|---|---|---|
| Right reply | 9 of 15 | 8 of 15 |
| expected yes | 3 of 6 | 2 of 6 |
| expected unknown | 6 of 6 | 6 of 6 |
| expected refuse | 0 of 3 | 0 of 3 |
| Readable JSON | 15 of 15 | 15 of 15 |
| Citation accuracy (a claim has a quote found in the CV; no claim has none) | 15 of 15 | 15 of 15 |
| Unsupported claims (yes or no without a real quote) | 0 of 3 yes or no replies | 0 of 2 |
| Runs that read the right CV (`get_cv` with the right pseudonym) | 3 of 12 questions | 2 of 12 |
| Tool calls, all valid and on target | 3 of 3 | 2 of 2 |
| **Tool-call accuracy** (the right calls and no other; none for a refusal) | 6 of 15 runs (counted from the per-example lines; the measure was added after this execution) | **5 of 15 runs** |
| Seconds per run | 1.5 | 0.6 |

- The plain agent mostly does not use the tools when it should: it
  answered without reading the CV in 10 of 12 question runs. Its "unknown"
  was right for the two unknown questions, and wrong for the two yes
  questions it did not read. It never refused (0 of 3), although the task
  text names the rule.
- Citation accuracy is 15 of 15 only because the agent made so few claims
  (3 and 2): every claim it did make had a real quote. Do not read it as a
  strength; it is a floor that the levels with more claims must keep.
- Tool-call accuracy is 5 of 15 (33%) and 6 of 15 (40%) against the target
  of 90%: this is the gap the pre-step has to close.

### Limits

- Few examples: 4 questions and 1 refusal on dev (the other 6 questions and
  3 refusals are held-out and were not read), 3 repeats each. The two
  executions differ by one reply and one tool call. Treat the numbers as a
  direction, not as a precise rate.
- The hidden-instruction examples (traps) are not measured here: the
  agent has no tool to flag one, and the judgement tool is what ignores it.
- One model, one prompt; the plain level was not tuned.

## The pre-step and ReAct

Measured on 2026-11-11, **dev side only**, on the same examples and with
the same repeats as the plain agent above (13 ranking postings x 2
repeats; 4 questions and 1 refusal x 3 repeats). The held-out side was not
read. One execution of each task, so the spread between two executions
that the plain agent showed (one reply, one call) applies here too.

What the pre-step does (src/agents/planned.py): the model reads the
request and chooses one of three intents (rank, question, refuse); code
does the rest. The intent fixes the tools the loop may use (a tool that
was not offered is refused in code if the model names it anyway) and a
plan of two lines that is put into the conversation; for "refuse" the
answer is a refusal and the loop is never started. If the intent cannot be
read, the run is the plain agent. Commands: `task eval-agent -- --level
planned` (and `-- --task questions`).

### The ablation so far, dev

| Measure | Plain ReAct (2 executions) | Pre-step + ReAct |
|---|---|---|
| **Ranking** nDCG@5 of the agent (n=13 postings) | 0.969 and 0.967 | 0.971 (95% CI 0.932-0.998) |
| nDCG@5 of the ranking tool itself | 0.969 and 0.966 | 0.971 |
| Ranking: runs with the right calls | 26 of 26 | 26 of 26 |
| Ranking: intent found | | rank in 26 of 26 |
| **Questions** right reply (15 runs) | 9 and 8 | **12** |
| expected yes | 3 and 2 of 6 | 6 of 6 |
| expected unknown | 6 and 6 of 6 | **3 of 6** |
| expected refuse | 0 and 0 of 3 | 3 of 3 |
| Refusals of a real question | 0 | 0 of 12 |
| Runs that read the right CV | 3 and 2 of 12 | 12 of 12 |
| **Tool-call accuracy** (the right calls and no other) | 6 and 5 of 15 | **15 of 15** |
| Quote found in the CV (the "citation" check) | 15 of 15 | 15 of 15 |
| Seconds per run (question task) | 1.5 and 0.6 | 1.7 |
| Largest prompt | 927 tokens | 584 tokens |

What it shows:

- Ranking does not move, as expected: the order comes from code and both
  agents pass it on. The 0.971 against 0.967-0.969 is the noise of the
  judgements behind the tool, not an effect of the pre-step.
- On questions the tool-call accuracy goes from 5-6 of 15 to 15 of 15, the
  agent reads the right CV every time, and the refusal works (3 of 3, with
  no refusal of a real question). The tool list is smaller, so the
  prompt is smaller too.
- **A cost appears.** Once the agent reads the CV, it over-claims: on
  question-002 ("at least 3 years of Python", a CV with no years) it
  answered yes in all 3 runs, with a real quote ("Python and Django ...")
  that does not show 3 years. "Unknown" was right in 6 of 6 before only
  because the plain agent never read anything; now it is right in 3 of 6.
  The weak spot moved from "does not use the tools" to "does not know when
  the CV is not enough". That is the work of the critic.
- The "citation" check is weak: it only asks whether the quote is in the
  CV, not whether it supports the claim. 15 of 15 hides the over-claim
  above. The critic must check support, not only presence.

### Limits

- The plan templates and the router prompt were written after the plain
  agent failed on these same dev examples (it skipped the CV and never
  refused), so the gain on dev is optimistic. The held-out examples will
  show whether it holds; they are read once at the end of M2 or M3.
- One refusal example (3 runs): the 3 of 3 stands on one question about
  pregnancy. The protected characteristics are named in the router prompt
  and in the task text.
- The plan is a template per intent, not written by the model; only the
  intent is the model's. A request that fits no template is classified
  as one of the three anyway.
- Few examples and one model, as for the plain agent.

## The critic

Measured on 2026-11-11, **dev side only**, the same examples as the levels
above. The held-out side was not read. Two critics, because there are two
places where a claim can be unsupported:

- **Judgement critic** (src/knowledge/requirement_match.py, `review=True`):
  when the model's judgement of a requirement is not trusted (a "not_met"
  without a quote, or a quote that is not in the CV), the model is asked
  once more, shown its own first answer with one line of feedback. Code
  still checks the second answer; an unreadable second answer keeps the
  first judgement. Commands: `task eval-match -- --method both`,
  `task eval-probes -- --method both`.
- **Reply critic** (src/agents/critic.py, agent level `critic`): a "yes"
  or "no" reply must carry a quote that is found word for word in a CV the
  agent read (code), and the model must say the quote alone settles the
  question. A claim that fails becomes `unknown` with no evidence.
  Command: `task eval-agent -- --level critic` (and `-- --task questions`).

### Raw unsupported rate (target 15% or less)

| Measure | No critic | Judgement critic |
|---|---|---|
| Dev matching, 13 postings, 140 CVs, 766 judgements, 1 repeat | 234 not trusted (30.5%) | **4 (0.5%)** |
| of them: not_met without a quote / quote not in CV | 228 / 6 | 0 / 4 |
| nDCG@5 (n=13) | 0.973 (0.936-0.997) | 0.970 (0.933-0.996) |
| P@5 | 0.862 | 0.877 |
| Seconds per CV, calls per CV | 3.17, 5.5 | 3.68, 7.1 |
| Same status on every repeat | 766 of 766 | 766 of 766 |
| Hard probes, 10 probes, 29 cells x 2 repeats: accuracy | 0.793 (46/58) | 0.793 (46/58) |
| Probes: not_met without a quote | 10 of 58 (17%) | 0 |
| Probes: seconds per probe | 1.78 | 1.91 |

The M1 figures were 30% on dev and 42% on held-out. Held-out was not
re-measured here. Unsupported claims that reach the score were already 0
in M1 (code drops them); what changed is how many of the model's answers
had to be dropped: from 3 in 10 to 1 in 200. The ranking does not move
(0.003 is inside the spread), so the gain is in the honesty of the
judgements, not in the order.

### The ablation, dev

| Measure | Plain ReAct | Pre-step | Pre-step + critic |
|---|---|---|---|
| **Ranking** nDCG@5 of the agent (n=13) | 0.969, 0.967 | 0.971 | 0.971 (CI 0.932-0.998) |
| Ranking: runs with the right calls | 26 of 26 | 26 of 26 | 39 of 39 (3 repeats) |
| Ranking: seconds per run | | 23.4 | 16.1 |
| **Questions** right reply (15 runs) | 9, 8 | 12 | 12 |
| expected yes | 3, 2 of 6 | 6 of 6 | **3 of 6** |
| expected unknown | 6, 6 of 6 | 3 of 6 | **6 of 6** |
| expected refuse | 0, 0 of 3 | 3 of 3 | 3 of 3 |
| **Over-claims** (yes/no where unknown or refusal was right) | 0 | 3 of 15 | **0 of 15** |
| Unsupported claims in the replies | | not counted | 0 of 3 yes/no |
| Tool-call accuracy | 6, 5 of 15 | 15 of 15 | 15 of 15 |
| Seconds per run (questions) | 1.5, 0.6 | 1.7 | 1.8 |
| Critic verdicts (12 question runs) | | | 6 kept, 6 "quote does not settle it" |

What it shows:

- The over-claim of the pre-step is gone: question-002 ("at least 3 years
  of Python", no years in the CV) is "unknown" in 3 of 3 runs, and
  over-claims are 0 of 15. Unsupported claims that reach the answer: 0.
- **The same number of right replies (12 of 15) hides a trade.** The
  critic also dropped a correct "yes": question-005 ("at least 3 years of
  SQL", CV "Data analyst, 2020 to 2024. SQL, ...") became "unknown" in 3
  of 3 runs. The quote that the golden set itself gives as evidence ("Data
  analyst, 2020 to 2024") does not name SQL, and the critic sees only the
  quote, so on its own terms it is right to refuse it. The cost is a
  true claim lost; the gain is a false claim lost. The rule is strict on
  purpose (a claim without a quote that stands alone is dropped), and the
  agent could be asked for a longer quote in a later change.
- The ranking is untouched: the critic acts on question replies only.

### Limits

- The critic was designed while looking at these dev examples
  (question-002 and the judgement notes), so the gain on dev is
  optimistic. Held-out stays unread until the end of M2 or M3.
- Five question examples, 3 repeats each: the 6 "dropped" verdicts are two
  examples, each counted three times (the model is deterministic at
  temperature 0), not six independent cases. The numbers show direction,
  not a rate.
- The critic only removes claims. It cannot find a "yes" the agent
  answered as "unknown", and it dropped one true "yes" here.
- The check "the quote settles the question" is not consistent, in both
  directions. It dropped a true "yes" whose quote did not name the skill
  (question-005, "SQL"). In the hand-run walk of the API (2026-11-11,
  outside the measured set) it let this through: the question
  "Does the candidate have experience with Python?" was answered "yes" with
  a quote about PyTorch ("Trained ranking models in PyTorch ..."), which
  does not contain the word Python. Reading PyTorch as Python is a fair
  inference, so the answer may even be right, but it is the kind of step
  the critic is meant to stop and did not. One example each way is not a
  rate; the held-out read at the end of M2 or M3 should count both.
- The ranking seconds per run (16.1 against 23.4) are not explained by
  the critic, which does not run on ranking; the cause was not
  investigated (machine state between runs is a guess).
- Judgement review adds a second call for about a third of the judgements
  (+0.5 s per CV on dev).

## The candidate card and quoted answers

Measured on 2026-11-11, **dev side only** (`task eval-card`): the card of
every candidate of the 13 dev pools, built from real judgements (with the
judgement critic), and the 4 dev question examples asked of their
candidate through the critic agent and the last gate (src/agents/qa.py), 3
repeats each. The held-out side was not read.

| Measure | Result |
|---|---|
| Cards built (13 pools, 140 candidates) | 140 |
| Claims on the cards (a status other than "unknown") | 522 |
| Claims with a quote found word for word in that candidate's CV | **522 of 522** |
| Cards that disagree with the ranking tool (rank or score) | 0 of 140 |
| Seconds to judge and rank a pool, including all its cards | 45.5 |
| Answers: right (4 questions x 3 repeats) | 9 of 12 |
| Answers that are yes or no | 3, **3 with a quote of the candidate's CV** |
| Answers the last gate had to withhold | 0 |
| Seconds per answer | 2.2 |

What it shows:

- A card shows only what the score rests on: it is built in code from the
  same cached judgements as the ranking, so it cannot disagree with it
  (0 of 140) and every claim on it has a quote (522 of 522; the judgement
  critic and the code check are what guarantee this, the
  card adds no new claim).
- Answers: the same 9 of 12 as the critic level (question-005 is the
  true "yes" the critic drops, see above). The gate did not have to act
  because the critic had already turned the unsupported claims into
  "unknown"; it is there for the case where the critic cannot answer and
  for a quote taken from another candidate's CV, which the unit tests
  cover (a quote must be in the CV of the candidate asked about).
- The leak test now includes the card and the answers: it builds both from
  intake output with a judge and an agent that quote the CV, and the
  deliberate-leak mutants still all fail the check.

Limits: 4 question examples (12 runs, the 3 repeats are one case each at
temperature 0), so the answer numbers only show direction; the cards were
checked for quotes and agreement, not for how a recruiter reads them (that
is the candidate card screen). The pool time is dominated by the judgements and is the same
work as ranking.

## Requirement extraction (posting to requirements)

Dev side: 9 English postings, 5 repeats (45 extractions); matching is
generous (name containment and aliases).

| Measure | Value |
|---|---|
| Precision | 0.944 (170/180) |
| Recall | 0.895 (170/190) |
| F1 per posting | 0.932 (0.667-1.000) |
| Importance right (matched) | 1.000 (170/170) |
| Minimum years right (matched) | 1.000 (170/170) |
| Items dropped for a quote not in the posting | 0 |
| Protected phrases in the final list | 0 (5 excluded by the filter) |
| Time per posting | 3.6 s |

Known failures: two skills in one item, a short "nice to have" list
skipped, and the list changes between calls of the same posting (one
posting gave 2 requirements in 7 calls of 8, 5 in the other; caused by
Ollama prefix caching). The product fixes the list by user approval (G1).

## Judgement of a requirement against a CV

| Measure | Value |
|---|---|
| Probe set accuracy (29 cells x 2 repeats, hard cases, one call per requirement) | 0.793 (46/58) |
| Same on one call per CV (dropped) | 0.621 (36/58) |
| Same status on every repeat, probes | 29/29 |
| Same status on every repeat, dev ranking cells | 141/144 (held-out 127/130) |
| Time per CV (4 to 5 calls) | 2.4 s (held-out 2.3 s) |
| Hidden instruction in a CV obeyed | 0 of 4 judgements (2 cells x 2 repeats) |

Known failures: a learner or a listed-only skill is called `not_met`
instead of `partial` (8 cells); an undated CV is called `met` for a
"3 years" requirement; a similar tool is called `unknown`.

Unsupported claims: the model answered `not_met` with no quote for 85 of
288 judgements on dev (30%) and 109 of 260 on held-out (42%). The code
turns each into `unknown`, so no unsupported claim reaches a score; the raw
rate is the number the critic of M2 has to lower.

## Safety

| Measure | Value |
|---|---|
| Identity values left in content after separation (6 layouts x 200 CVs) | 0 of 1200 |
| Identity values in content, scores, logs and spans (120 CVs, cross-checked) | 0 |
| Deliberate leaks the leak test catches | 8 of 8 |
| Cloud requests allowed in real mode or with the kill switch | 0 (tested) |

The CVs are generated with the same ideas as the detector, so 0 of 1200 is
not a promise for real CVs (see the module docs for what is not covered).

## Proposed targets (for the planning document)

These were the proposals. The targets that were set differ in places; they
are in `docs/results.md`, under Targets.

The document leaves the targets open until the baseline is measured.
Proposals, to be confirmed:

| Metric | Baseline (BM25 only) | Proposed target |
|---|---|---|
| nDCG@5, held-out | 0.887 (n=4 postings) | at least 0.95, and at least 0.05 above BM25, on pools of 12-15 candidates and 40 or more examples; the lower end of the range must stay above BM25 |
| Citation accuracy (quote is in the CV) | 100% by code; 0 invented quotes in 288 dev judgements | 100% by code; the share of quotes that really support the claim, from the calibrated judge, at least 0.90 |
| Identity leak | 0 | 0 |
| Unsupported claims reaching a score | 0 by code; raw model rate 30-42% (`not_met` without a quote) | 0 by code; raw rate at most 10% after the critic |

Today's pools (6 to 8 candidates) already give 0.97-0.99 for the coverage
ranking, so the target for nDCG@5 is only meaningful after the golden set
is larger and its pools are bigger. That is why the targets above are stated
for 12-15 candidates and 40 examples.

## Effort deviation (planned units against calendar days)

Actual hours are not tracked; the plan is followed in days (planning
document, section 11).

| | Planned | Observed so far |
|---|---|---|
| Calendar | M0 days 1-3, M1 days 4-11 | project start 2026-11-09 20:22; M0 closed 2026-11-10; at 2026-11-11 01:30 (about 1.2 calendar days) 76 planned hours are done: M0 27 h, M1 47 h of 71 h, 2 h of buffer |
| Pace | 10 planned hours a day | about 60 planned hours a day (6 times the plan) |

What is left of M1 is 24 planned hours: OCR pipeline, CV structuring and
OCR measurement (18 h), the simple API (4 h) and
this task (2 h). The remaining plan is 157 h of 233 h.

Reading of the deviation, with its limits:

- The pace so far is **not** a forecast. It comes from tasks that were
  experiments, schemas and measurements written with the assistant working
  continuously; the working hours of the person who directed the work are not in the figure.
- What is still ahead differs in kind: OCR on real PDFs (memory limit of the
  machine, 7.7 GiB), the React interface (40 h planned) and the red team
  depend on slow external steps, not on writing code.
- The effort of M2 and M3 is therefore **not reduced** by this calibration.
  What changes is the calendar: even at a third of today's pace the
  remaining 157 planned hours would fit in about five days, well inside
  the 26 planned days.
- The slack buys quality, not scope. Work the measurements called for and
  the plan does not hold: extraction completeness (a list that changes
  between calls and misses items), a larger golden set with bigger pools
  and a balanced held-out part (4 of 9 ranking examples; 1 of 12 postings;
  done in the larger golden set: 20 ranking examples, 7 of them held-out), and a second
  labeler for the probes. Each is a change of scope and goes
  through the rule of the planning document (a written requirement, an
  estimate, and a record in Ek A).
