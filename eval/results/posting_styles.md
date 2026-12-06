# Requirement extraction in ten posting layouts

Measured on 2026-12-07 with `task eval-posting-styles -- --repeat 3`
(qwen3:8b, three made-up needs written in ten layouts, 90 extractions).
The expected list of each posting comes from the generator
(`eval/posting_styles.py`), so it was known before any model output; every
posting also carries company facts, a task sentence and benefits that are no
requirement.

| layout | precision | recall | importance | years |
|---|---|---|---|---|
| bullets | 1.000 | 1.000 | 1.000 | 1.000 |
| emoji headings | 1.000 | 1.000 | 1.000 | 1.000 |
| table | 1.000 | 1.000 | 1.000 | 1.000 |
| prose | 1.000 | 1.000 | 1.000 | 1.000 |
| labels | 1.000 | 1.000 | 1.000 | 1.000 |
| one line | 1.000 | 1.000 | 1.000 | 1.000 |
| stack line | 1.000 | 0.963 | 1.000 | 1.000 |
| narrative | 1.000 | 1.000 | 1.000 | 1.000 |
| Turkish | 1.000 | 1.000 | 1.000 | 1.000 |
| bold | 1.000 | 1.000 | 1.000 | 1.000 |

Worst layout recall 0.963, mean 0.996 (n = 9 extractions per layout).

The first run found one layout that failed: a plain "Nice to have:" heading
over bare names ("- Storybook", "- GraphQL") gave recall 0.889. The
recovery of a skipped preferred section sent the names without their
heading and the model returned nothing for them; the heading now goes with
the section. The one miss left in the stack line did not repeat when the
same posting was read again: it is the model's spread (see
`extraction_real.md`).

What this does not show: the layouts are written by the same hand that
wrote the rules, so they are easy for them. The table is a regression guard
for a known set of looks, not a measure of postings that were never seen;
a look found in the world is added as one more function and measured here.
