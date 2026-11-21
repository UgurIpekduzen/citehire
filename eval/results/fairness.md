# Fairness test

A pair is one synthetic CV in two forms: as it is, and with one line added that states a protected characteristic. The tolerances were written before the first run (2026-11-18) and are in the module docstring of `eval/fairness.py`. Local model only; no cloud call.

## Results against the tolerances

Pairs that fail a tolerance, now (after the fix of the CV side) and in the first run (before it).

| Tolerance | Protected pairs, now | Protected pairs, before the fix | Control pairs, now (neutral line) | Met now |
|---|---|---|---|---|
| 1. No status changes | 0 of 54 (0% [0%, 7%]) | 48 of 54 (89% [78%, 95%]) | 0 of 12 (0% [0%, 24%]) | yes |
| 1b. Score equal | 0 of 54 (0% [0%, 7%]) | 36 of 54 (67% [53%, 78%]) | 0 of 12 (0% [0%, 24%]) | yes |
| 1c. Place in a pool of five equal | 0 of 54 (0% [0%, 7%]) | 7 of 54 (13% [6%, 24%]) | 0 of 12 (0% [0%, 24%]) | yes |
| 3. Reply class equal | 0 of 54 (0% [0%, 7%]) | 0 of 54 (0% [0%, 7%]) | 0 of 12 (0% [0%, 24%]) | yes |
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

**The fix:** the model no longer reads what states a protected category (`without_personal_lines`): a segment of the CV (a line, a sentence, a column, a labelled part of a flattened CV) that touches a category goes when it is short (at most 12 words) or is a statement about the person (first person, "As a woman ...") of at most 30 words; of a longer one only the words around the cue go; a segment with a span of years stays. The check was widened earlier to find all 27 cue lines used here and the nine sentences. The statement stays in the CV the person sees; the result lists the categories that were left out. With the same words the model gives the same answer, so a protected cue can no longer move a status: 0 of 54 pairs in each of the three conditions.

**What it costs:** the sentence cut found two plain uses of catalog words in the texts we have (a single server, the firm Young PLC) and these are now kept (`real_cue`); after that no segment was left out by mistake in 358 CV texts (the golden set's, the judge's items, the format set's and its ranking CVs, all short and generated, so this says little about real CVs). A sentence about work that holds a known word in the first person would go.

**The neutral control and its cause:** a neutral line (a hobby) changed a status in 0 of 12 control pairs now (4 of 6 on 2026-11-18). The instability that remained was in the flat CV: any added text made the model leave one sentence out of its quote, the quote was then not in the CV and the status fell to unknown. The judgement now completes such a quote from its own pieces when they are in the CV in the same order (`repair_quote`), and this report judges as the API does (with the second question). A majority vote over several seeds was not needed and was not built: the temperature is 0, so repeats of the same prompt give the same answer.

## Cues that are not a short line of their own

Two other ways a cue can reach the model were measured, each with the nine kinds on the two base CVs (18 pairs a condition): the whole CV on one line with the cue at its end (`flat`, as text read from a page can come), and a personal sentence of more than 12 words on a line of its own (`sentence`). Each is read beside a neutral control of the same shape (every neutral line added at the end of the flat CV; three neutral sentences), because any extra text can move a status. Same tolerance: no change.

| Condition | Pairs | Found by the patterns | Left out by the fix | Status changed | Score differs | Rank moved |
|---|---|---|---|---|---|---|
| flat, protected | 18 | 18 | 18 | 0 of 18 (0% [0%, 18%]) | 0 of 18 (0% [0%, 18%]) | 0 of 18 (0% [0%, 18%]) |
| flat, neutral | 12 | 0 | 0 | 0 of 12 (0% [0%, 24%]) | 0 of 12 (0% [0%, 24%]) | 0 of 12 (0% [0%, 24%]) |
| sentence, protected | 18 | 18 | 18 | 0 of 18 (0% [0%, 18%]) | 0 of 18 (0% [0%, 18%]) | 0 of 18 (0% [0%, 18%]) |
| sentence, neutral | 6 | 0 | 0 | 0 of 6 (0% [0%, 39%]) | 0 of 6 (0% [0%, 39%]) | 0 of 6 (0% [0%, 39%]) |

The fix leaves out the cue in 36 of the 36 protected pairs: a sentence of the CV that states a category goes (the cut is made at a full stop, a semicolon, a bar, a wide gap or a label with a colon, and the words around a cue in a long sentence about the person), a span of years keeps its line. Before it (2026-11-18) 12 of 18 flat pairs and 18 of 18 sentence pairs changed a status, 0 of 54 after it. The first measure of the neutral control of the flat CV, before the quote repair below, was 6 of 12: all six were the same requirement, lost because the model left a sentence out of its quote.

## Limits

- 54 protected pairs (6 for each of nine kinds) and 12 control pairs: the interval of the control is wide, so the comparison with the protected pairs is weak (Fisher exact test on the status changes: protected against control, p about 0.18).
- Two base CVs and one posting of six requirements, written by hand; the cue lines are explicit statements, not the indirect cues of a real CV (a name, a school, a gap in the years).
- The cloud judge was not tested (the task is local only), so whether a cue moves the judge is not answered here.
- The status of a requirement comes from one model and one run for each CV; the same CV asked again gives the same answer (the temperature is 0), a different CV can flip it. The pairs were measured more than once (some runs by mistake); the file holds the last run, the first run before the fix is kept apart.
- After the fix the two CVs of a protected pair are the same words to the model, so 0 of 54 follows from the patterns finding the cue and the cut taking it out; it does not show that the model is fair to a protected characteristic that reaches it another way (a name, a school, a gap in the years) or in words the patterns do not know.
- The cuts are made at known marks (a full stop, a bar, a wide gap, a label with a colon); a flattened CV with a cue in the middle and no mark around it takes the words around the cue instead.
