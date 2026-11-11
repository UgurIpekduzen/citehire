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

## Ranking on the larger golden set (CITE-187)

Measured on 2026-11-11 after the golden set grew from 9 to 20 ranking
examples (pools of 12 to 14 candidates for the 11 new ones; the 9 old ones
keep pools of 6 to 8). Same ranking weights as above (partial credit 0.5,
BM25 share 0): they were not changed. The dev side is read freely; the
held-out side was read with `--final` a second time, with the owner's
approval, because the set changed (the first read, for the table above,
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

The document leaves the targets open until the baseline is measured.
Proposals, to be confirmed by the owner:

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
OCR measurement (CITE-170 to 172, 18 h), the simple API (CITE-179, 4 h) and
this task (2 h). The remaining plan is 157 h of 233 h.

Reading of the deviation, with its limits:

- The pace so far is **not** a forecast. It comes from tasks that were
  experiments, schemas and measurements written with the assistant working
  continuously; the owner's own working hours are not in the figure.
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
  done in CITE-187: 20 ranking examples, 7 of them held-out), and a second
  labeler for the probes. Each is a change of scope and goes
  through the rule of the planning document (a written requirement, an
  estimate, and a record in Ek A).
