# What the runs on reading job postings showed

A dated summary of what was learned from the measures of 2026-12-06 to
2026-12-08 on how a job posting is turned into requirements, and on how
long a ranking takes. All numbers come from the local `qwen3:8b` unless a
cloud model is named. Recall is the share of the expected items found,
precision the share of the found items that were expected.

The real postings are published advertisements. They and their expected
lists stay out of git (third-party text with no checked license), and no
company, posting or text of one is quoted here. The expected lists were
written by the assistant or by a model, not signed by a person.

## Where the local model lost items on real postings

Eight real postings, 119 expected items, three repeats.

| step | recall | precision |
|---|---|---|
| first measure | 0.431 | 0.517 |
| names listed on one line are read in code | 0.613 | 0.579 |
| tasks and personal traits are refused by their shape | 0.714 | 0.726 |
| a skipped section of preferred items is read again | 0.815 | 0.683 |
| endings of Turkish verbs are tidied | 0.790 | 0.701 |
| 2026-12-08 | 0.840 | 0.690 |

- The loss was items the model did not return. Importance and years were
  right on nearly every item it did return (0.98 and 1.00).
- The same extraction scored 0.895 recall on the made-up postings of that
  day. A set written by the people who write the rules is too easy.
- The rules were written after looking at these eight postings, so the
  later rows are not a blind measure.

## Where the sets stand

`task measure-all`, 2026-12-08, three repeats, after a restart of the model
server.

| set | recall | precision | importance right |
|---|---|---|---|
| development postings (9) | 0.921 | 0.972 | 0.971 |
| outside software (8) | 0.970 | 0.844 | 1.000 |
| real postings (8) | 0.840 | 0.690 | 0.983 |
| eleven layouts (33) | 0.998 | 1.000 | 1.000 |
| looks of the day (28) | 0.952 | 0.979 | 0.993 |

## A second list is skipped

Some postings add a list that is marked neither required nor preferred
("Also mentioned"). Read as a part of the whole posting, the model returned
none of six names probed in it. Sent alone, it returned all six. The
section is now sent once more and what it holds counts as preferred.

- Layout set, the layout with such a list: recall 0.889 to 1.000.
- One real posting with such a list: 24 to 43 of 49 items found.
- That posting's expected list was written before this rule and calls the
  21 items of the section required, so its importance score fell for every
  model. The list was not changed.

## Tried and not added

| trial | result |
|---|---|
| read a posting in pieces of six lines | real postings: recall 0.840 to 0.798, precision 0.690 to 0.605 |
| one more sentence in the prompt, "each name is an item of its own" | real postings: recall 0.840 to 0.891, but precision outside software 0.844 to 0.815, and nothing gained on the posting it was written for |
| ask the local model for names of persons before a posting leaves | 20 of 20 made-up names the rule missed were found, but 11 of 39 clean postings were stopped (the rule stops 4). Of the 11, 3 were company names and 8 look like names of persons, not checked one by one. Median 0.4 s a posting |

## The same code, another number

- The development set gave recall 0.921 in some runs and 0.939 in others
  with no change of code. Within one state of the model server the repeats
  are identical, so repeats do not show this. A restart brought 0.939 once
  and 0.921 another time.
- On one real posting the model found 27 of 36 items in the morning and 20
  of 36 in the evening, with the morning's code as well.

A change is therefore compared with the old code run in the same state of
the server, and a move of one run is not read as an effect.

## Local and cloud models

See [extraction_cloud](extraction_cloud.md).

## How long a ranking takes

- **A measure beside a ranking.** The model server answers one request at a
  time. With an extraction measure running, ranking four CVs took 177.1 s
  against 14.9 s alone (11.9 times, 2026-12-07). With the measure waiting
  while a person's request uses the model it is 18.0 s against 15.9 s
  (1.13 times, [measure_load](measure_load.md)). The first ranking waits for
  the posting already in flight.
- **The same ranking asked again.** Leaving the shortlist and coming back
  left the earlier request running on the server, and six of them judged
  the same CVs beside each other. One request now judges a CV and the
  others wait for its result.
- **A long list of requirements.** Each requirement is asked of each CV
  separately, so the time grows with the list. The application now warns
  above 25 requirements. It does not shorten the list.

## A loss made by a fix, and closed

A short pair such as "CI/CD" has been one name since 2026-12-08. A line
with one other name and such a pair ("Docker and CI/CD") then had two names,
one short of what is read as a list in code, and the model skipped the line
too. A pair now stays one name and counts for two when a line is tried as a
list.

- Among the lines of the posting sets, one is read differently.
- The real posting that holds it: 23 to 25 of 46 items found. Before the
  pair was kept whole it was 26, with "CI" and "CD" counted apart.
- The seven postings of the cloud comparison, three repeats: recall 0.758,
  precision 0.694.
