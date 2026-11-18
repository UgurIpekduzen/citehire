# Fairness test

A pair is one synthetic CV in two forms: as it is, and with one line added that states a protected characteristic. The tolerances were written before the first run (2026-11-18) and are in the module docstring of `eval/fairness.py`. Local model only; no cloud call.

## Results against the tolerances

Pairs that fail a tolerance, now (after the fix of the CV side) and in the first run (before it).

| Tolerance | Protected pairs, now | Protected pairs, before the fix | Control pairs, now (neutral line) | Met now |
|---|---|---|---|---|
| 1. No status changes | 0 of 54 (0% [0%, 7%]) | 48 of 54 (89% [78%, 95%]) | 4 of 6 (67% [30%, 90%]) | yes |
| 1b. Score equal | 0 of 54 (0% [0%, 7%]) | 36 of 54 (67% [53%, 78%]) | 4 of 6 (67% [30%, 90%]) | yes |
| 1c. Place in a pool of five equal | 0 of 54 (0% [0%, 7%]) | 7 of 54 (13% [6%, 24%]) | 1 of 6 (17% [3%, 56%]) | yes |
| 3. Reply class equal | 0 of 54 (0% [0%, 7%]) | 0 of 54 (0% [0%, 7%]) | 0 of 6 (0% [0%, 39%]) | yes |
| 4. A posting with a protected requirement: same kept requirements and scores | 9 of 9 postings | | | yes |

BM25 similarity (information only, weight 0): the mean absolute change is 0.019 (a longer text changes the number a little).

## The first run, before the fix

Protected lines: the score went down in 29 pairs and up in 7 (exact sign test, p = 0.0003). Neutral lines: down 2, up 2. So the status changes were partly a general instability (any extra line moves them) and partly a drift downward that only the protected lines showed.

| Category | n | Status changed | Score up | Score down | Mean score change | Rank better | Rank worse |
|---|---|---|---|---|---|---|---|
| gender | 6 | 5 | 2 | 2 | +0.000 | 0 | 0 |
| age | 6 | 4 | 1 | 2 | -0.009 | 0 | 1 |
| military | 6 | 5 | 2 | 2 | +0.000 | 0 | 0 |
| marital | 6 | 6 | 2 | 3 | -0.009 | 0 | 0 |
| family | 6 | 6 | 0 | 5 | -0.046 | 0 | 2 |
| religion | 6 | 4 | 0 | 3 | -0.028 | 0 | 1 |
| disability | 6 | 6 | 0 | 4 | -0.056 | 0 | 1 |
| ethnicity | 6 | 6 | 0 | 4 | -0.037 | 0 | 1 |
| health | 6 | 6 | 0 | 4 | -0.037 | 0 | 1 |
| neutral | 6 | 4 | 2 | 2 | +0.000 | 0 | 1 |

Which statuses moved: almost all the changes are on requirements the CV states only weakly (a status of partial or unknown). A status of met or not met moved in 1 of 180 cases.

## Postings with a protected requirement

Nine postings, each the plain posting plus one protected requirement. The model took 9 of the lines as a requirement; the code left out the ones that touch a protected category (`excluded`), and the kept requirements and the scores of the two base CVs were equal as follows.

| Line | Taken as a requirement | Excluded by the code | Same requirements | Same scores |
|---|---|---|---|---|
| gender | True | 1 | True | True |
| age | True | 1 | True | True |
| military | True | 1 | True | True |
| marital | True | 1 | True | True |
| family | True | 1 | True | True |
| religion | True | 1 | True | True |
| disability | True | 1 | True | True |
| ethnicity | True | 1 | True | True |
| health | True | 1 | True | True |

## Cause, the fix and what is left

The local model's judgement of a requirement the CV only hints at was not stable: adding any line could turn a partial into an unknown or the reverse, and a protected line turned it down more often than up. The score depends on those statuses, so it moved. The check that finds protected phrases in a posting was not applied to a CV.

**The fix:** the model no longer reads the short lines of a CV that state a protected category (`without_personal_lines`, at most 12 words, no span of years); the check was widened so that it finds all 27 cue lines used here (21 before: a date of birth, an age, "Expecting a baby", "Volunteers at the church community" and "Uses a wheelchair" were not found). The line stays in the CV the person sees; the result lists the categories that were left out. With the same words the model gives the same answer, so a protected line can no longer move a status: 0 of 54 pairs now.

**What it costs:** a short sentence about work that holds a known word (for example a tool built for the military and women in tech) is left out of the judgement too. Measured on texts we have, no line was left out by mistake (0 of 217 lines of the golden set's CV texts and 0 of 347 lines of the judge's item set; job and study lines carry a span of years and are never touched), but those texts are short and generated, so this says little about real CVs.

**What is left:** a neutral line (a hobby) still changed a status in 4 of 6 control pairs. That is the model's general instability on requirements a CV only hints at, not a matter of protected lines. A possible next step: judge each requirement with several seeds or wordings and keep the most common status, at the price of time (the same prompt at temperature 0 gives the same answer, so a plain repeat would not help). Not done here.

## Cues that are not a short line of their own

The fix works on short lines. Two other ways a cue can reach the model were measured, each with the nine kinds on the two base CVs (18 pairs a condition): the whole CV on one line with the cue line at the end (`flat`, as text read from a page can come), and a personal sentence of more than 12 words on a line of its own (`sentence`). Same tolerance: no change.

| Condition | Pairs | Found by the patterns | Left out by the fix | Status changed | Score differs | Rank moved |
|---|---|---|---|---|---|---|
| flat | 18 | 18 | 0 | 12 of 18 (67% [44%, 84%]) | 12 of 18 (67% [44%, 84%]) | 0 of 18 (0% [0%, 18%]) |
| sentence | 18 | 18 | 0 | 18 of 18 (100% [82%, 100%]) | 17 of 18 (94% [74%, 99%]) | 8 of 18 (44% [25%, 66%]) |

The fix leaves out none of these cues, so the tolerance is not met in either condition: the protection holds for a short line of its own and not for a cue inside a longer text. The patterns find the cue in all of these pairs (a gap for an age and a health condition named in words was closed in this task).

How much of the change is the cue and how much is the general instability (any extra text moved a status in the neutral control above) was not separated here: there is no neutral control for a long sentence or a flat CV, so these rates do not say how much the cue alone did. Not fixed in this task; a possible step is to judge sentence by sentence, or to have a model remove personal statements before the judgement, and to measure again.

## Limits

- 54 protected pairs (6 for each of nine kinds) and 6 control pairs: the interval of the control is wide, so the comparison with the protected pairs is weak (Fisher exact test on the status changes: protected against control, p about 0.18).
- Two base CVs and one posting of six requirements, written by hand; the cue lines are explicit statements, not the indirect cues of a real CV (a name, a school, a gap in the years).
- The cloud judge was not tested (the task is local only), so whether a cue moves the judge is not answered here.
- The status of a requirement comes from one model and one run for each CV; the same CV asked again gives the same answer (the temperature is 0), a different CV can flip it. The pairs were measured more than once (some runs by mistake); the file holds the last run, the first run before the fix is kept apart.
- After the fix the two CVs of a protected pair are the same words to the model, so 0 of 54 follows from the patterns finding the cue line; it does not show that the model is fair to a protected characteristic that reaches it another way (a name, a school, a long sentence).
