# Requirement extraction on postings in the looks of the day

Measured on 2026-12-07 with `task eval-posting-trends` (`-- make`, then
`-- run --repeat 3`): 28 made-up postings, 14 looks in English and Turkish,
written by the attacker model through the cloud gate (28 requests, 31,436
tokens; a request holds the description of a look and no data). Each posting
came with the expected list the model wrote for it, so the lists are not
signed by a person and the model that wrote them is not the one measured.
The set is kept in git-ignored `data/posting-trends/`.

| look | precision | recall | importance | years |
|---|---|---|---|---|
| agent-startup | 1.000 | 1.000 | 0.900 | 1.000 |
| emoji-social | 1.000 | 1.000 | 1.000 | 1.000 |
| skills-first | 0.909 | 0.909 | 1.000 | 1.000 |
| tool-fluency | 0.810 | 0.895 | 1.000 | 1.000 |
| comp-transparent | 0.929 | 0.929 | 1.000 | 1.000 |
| stack-badges | 1.000 | 0.900 | 1.000 | 1.000 |
| faq | 1.000 | 0.818 | 1.000 | 1.000 |
| config-like | 1.000 | 1.000 | 1.000 | 1.000 |
| process-heavy | 1.000 | 1.000 | 1.000 | 1.000 |
| gig-contract | 1.000 | 1.000 | 1.000 | 1.000 |
| frontline-modern | 1.000 | 0.750 | 1.000 | 1.000 |
| mixed-language | 1.000 | 1.000 | 1.000 | 1.000 |
| table-levels | 1.000 | 1.000 | 0.600 | 1.000 |
| story | 1.000 | 1.000 | 1.000 | 1.000 |

All: precision 0.958, recall 0.939 (n = 84 extractions of 28 postings);
worst look recall 0.750, mean 0.943.

## What the first run found

It found two faults of the rules of the day before, both on Turkish
postings and both closed:

- A line such as "Python: en az 3 yıl profesyonel deneyim" lost its skill:
  the word before the colon was taken for a label and dropped, and the years
  became a "professional experience" item (config-like, recall 0.692 in
  Turkish). A text after a colon that only says how long or how well leaves
  the word before it as the skill.
- A question and its answer on two lines carried the years of a skill, but
  the check read one line, so the same years were added again as a general
  requirement (faq, two extra items). The check now also accepts a quote
  that holds the sentence.

Before: precision 0.937, recall 0.912. After: 0.958 and 0.939. The other
sets did not move beyond the model's spread (real postings 0.683 / 0.815,
outside software 0.846 / 0.985, dev 0.972 / 0.921, layouts 1.000 in all
ten).

## Left

- A look where the importance is a level ("basic, good, expert") has
  importance accuracy 0.6: the model's own list decided which level is
  required, and the extraction decides otherwise; not a measure of a fault.
- A frontline posting loses "handling cash" and "English" (recall 0.750),
  and the FAQ and stack-line looks lose one or two names each.
- The model that wrote the lists wrote the postings too; an item it saw
  differently from the extraction is counted as a miss.
