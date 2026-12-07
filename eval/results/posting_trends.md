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

- The table of levels read at importance 0.6 on several runs; see the next
  section.
- A frontline posting loses "handling cash" and "English" (recall 0.750),
  and the FAQ and stack-line looks lose one or two names each.
- The model that wrote the lists wrote the postings too; an item it saw
  differently from the extraction is counted as a miss.

## A table of levels read in code (2026-12-07)

The two postings of the "table-levels" look say next to the table which
levels are required and which are preferred. The model's reading of that
legend changed from run to run (importance 0.600 to 0.867 for the look), and
in one recorded answer four of the five rows of the Turkish posting were the
wrong way round. `src/knowledge/level_tables.py` now reads it in code: a
cell that is only a strength word, or a legend that names every level of a
column as required or preferred, decides the row.

On the same recorded model answers, importance right with the rule off and
on: the looks of the day 135/140 and 139/140, the "table" layout 18/18
both, dev 34/35 both, outside software 65/65 both, real postings 99/100
both. The rule applies to the two table postings and the three table
layouts and to no other posting.

Limits: the rule was written from these two postings, so it is no held-out
result. A table with no "|" marks, a legend that names no level ("Basic and
above") and one that joins both importances with a comma only are not read,
and the model's answer stays.

