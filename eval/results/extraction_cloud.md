# Requirement extraction: the local model against a cloud model

Measured on 2026-12-08 with `task eval-postings` (local, `qwen3:8b`) and
`task eval-posting-cloud` (cloud, through the cloud gate). The same
extraction code surrounds every model, so the difference is the model's
answer. The postings are published job advertisements from real companies.
They and their expected lists stay in the git-ignored `data/real-postings/`
(third-party text with no checked license), and no company, posting or
skill is named here. The expected lists were written by the assistant, not
signed by a person.

Recall is the share of the expected items found, precision the share of the
found items that were expected.

## Seven postings

One pass for each model, 132 expected items.

| model | recall | precision |
|---|---|---|
| local `qwen3:8b` | 0.765 (101/132) | 0.687 (101/147) |
| `gpt-6-luna` | 0.970 (128/132) | 0.610 (128/210) |
| `gemini-3.8-flash` | 0.689 (91/132) | 0.636 (91/143) |

`gemini-3.8-flash` read 8 of 46 items on one posting, which is most of its
gap. The identity scan stopped 2 of 8 postings by reading a heading as a
person's name, so eight became seven. The scan of a posting has since been
written apart from the scan of a CV (`src/identity/posting_scan.py`).

## Six newer postings

One of the six states no requirement at all and both models returned
nothing for it, so the numbers rest on five postings and 154 expected
items. One pass each.

| model | recall | precision | importance right |
|---|---|---|---|
| local `qwen3:8b` | 0.604 (93/154) | 0.802 (93/116) | not recorded |
| `gpt-6-luna` | 0.987 (152/154) | 0.840 (152/181) | 0.987 |

The cloud run took 6 calls and 18,941 tokens, under one US cent at the
price of that day.

## Measured again after the rule changes

The same two sets on commit 3a71aec, later on 2026-12-08, one pass for each
model, the local one included. The first numbers are in brackets.

| postings | model | recall | precision |
|---|---|---|---|
| seven | local `qwen3:8b` | 0.742 (0.765) | 0.690 (0.687) |
| seven | `gpt-6-luna` | 0.970 (0.970) | 0.646 (0.610) |
| seven | `gemini-3.8-flash` | 0.871 (0.689) | 0.706 (0.636) |
| six | local `qwen3:8b` | 0.682 (0.604) | 0.814 (0.802) |
| six | `gpt-6-luna` | 0.987 (0.987) | 0.809 (0.840) |
| six | `gemini-3.8-flash` | 0.922 (not run) | 0.893 |

- Most of the move of `gemini-3.8-flash` is one posting where it read 32 of
  46 items this time and 8 the first time. One pass can differ that much, so
  these runs do not rank the two cloud models.
- Importance right on the six postings is 0.862 (`gpt-6-luna`) and 0.852
  (`gemini-3.8-flash`). Nearly all of the misses are one posting whose
  expected list calls the items of an unmarked second list required, which
  the application now reads as preferred. Without it both are about 0.97.
- The local model's gain on the six postings is that second list. See
  [reading_findings](reading_findings.md), which also tells of a loss on one
  of the seven, closed after this run.

## The local model on the current rules

Measured before the changes above.

`task measure-all` on commit 81d2e50, three repeats. All five sets give the
same precision and recall as the run of the day before (commit b0a62bc), so
the rule changes in between did not move them.

| set | recall | precision | importance right |
|---|---|---|---|
| development postings (9) | 0.939 | 0.973 | 0.972 |
| outside software (8) | 0.985 | 0.853 | 1.000 |
| real postings (8) | 0.843 | 0.684 | 0.983 |
| ten layouts (30) | 1.000 | 1.000 | 1.000 |
| looks of the day (28) | 0.952 | 0.979 | 1.000 |

## What follows from it

- The local model's gap is items it does not return, not wrong ones. It is
  wider on the newer postings, which list many tools in long lines.
- The application therefore offers the cloud reading as an option a person
  turns on, and keeps the local model as the default and the fallback. A
  posting the identity scan stops (a name, an e-mail, a phone number or a
  link) is read locally.
- How uploaded postings are read from here on is counted in the application
  itself (System page, "Real use").

## What these numbers do not show

- A single pass for each model: the spread between runs is not measured.
- The sets are small and were not held out. Rules of the extraction were
  written after looking at postings like these.
- Nothing about bias: whether a model reads two postings that differ only
  in wording differently was not tested.
