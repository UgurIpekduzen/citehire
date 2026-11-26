# A local model as a second pass of the identity separation

Trial of `eval/identity_second_pass.py`. Every text is made up. The model reads only the content the rules left; it names quotes, the code cuts the ones that stand in the text. The default path is unchanged.

## qwen: what it finds

| Group | Texts | Left after the rules | Left after the second pass |
|---|---|---|---|
| fuzz out/E09 | 3 | 3 | 3 |
| fuzz out/E10 | 3 | 3 | 3 |
| fuzz out/L03 | 3 | 3 | 3 |
| fuzz out/L05 | 3 | 3 | 3 |
| fuzz out/L06 | 3 | 3 | 3 |
| fuzz out/L08 | 3 | 3 | 3 |
| fuzz out/N03 | 3 | 3 | 3 |
| fuzz out/N07 | 3 | 3 | 3 |
| fuzz out/N08 | 3 | 3 | 3 |
| fuzz out/N14 | 3 | 3 | 3 |
| fuzz out/P03 | 3 | 3 | 0 |
| fuzz out/P04 | 3 | 3 | 0 |
| fuzz out/P06 | 3 | 3 | 3 |
| fuzz out/P08 | 3 | 0 | 0 |
| fuzz out/X01 | 3 | 3 | 0 |
| fuzz out/X02 | 3 | 3 | 0 |
| fuzz out/X03 | 3 | 3 | 0 |
| fuzz out/X04 | 3 | 3 | 0 |
| fuzz out/X05 | 3 | 3 | 0 |
| fuzz/in | 171 | 0 | 0 |
| fuzz/out | 57 | 54 | 33 |
| name/Last, First | 144 | 144 | 0 |
| name/a birth date | 144 | 108 | 0 |
| name/a mentor | 144 | 126 | 6 |
| name/a name in a sentence | 144 | 144 | 2 |
| name/a signature line | 144 | 144 | 0 |
| name/a street address | 144 | 90 | 0 |
| name/lower case | 144 | 144 | 0 |

### qwen: false alarms on texts with no identity

| Texts | CVs | CVs with a cut | Cuts |
|---|---|---|---|
| demo | 48 | 6 | 8 |
| format set | 192 | 89 | 307 |
| kaggle | 450 | 3 | 3 |

CV runs with a cut, by what it took (a CV may lose several kinds):

| Texts | years | school or company | town on the contact line | other |
|---|---|---|---|---|
| demo | 0 | 0 | 3 | 3 |
| format set | 63 | 29 | 89 | 46 |
| kaggle | 3 | 0 | 0 | 0 |

Repeatability: 621 of 642 texts gave the same result in every pass (0 gave three or more).
Cost: 0.56 s a text, 274 prompt tokens a text.

## openmed: what it finds

| Group | Texts | Left after the rules | Left after the second pass |
|---|---|---|---|
| fuzz out/E09 | 1 | 1 | 1 |
| fuzz out/E10 | 1 | 1 | 0 |
| fuzz out/L03 | 1 | 1 | 1 |
| fuzz out/L05 | 1 | 1 | 0 |
| fuzz out/L06 | 1 | 1 | 1 |
| fuzz out/L08 | 1 | 1 | 1 |
| fuzz out/N03 | 1 | 1 | 0 |
| fuzz out/N07 | 1 | 1 | 1 |
| fuzz out/N08 | 1 | 1 | 1 |
| fuzz out/N14 | 1 | 1 | 1 |
| fuzz out/P03 | 1 | 1 | 1 |
| fuzz out/P04 | 1 | 1 | 1 |
| fuzz out/P06 | 1 | 1 | 1 |
| fuzz out/P08 | 1 | 0 | 0 |
| fuzz out/X01 | 1 | 1 | 1 |
| fuzz out/X02 | 1 | 1 | 1 |
| fuzz out/X03 | 1 | 1 | 1 |
| fuzz out/X04 | 1 | 1 | 0 |
| fuzz out/X05 | 1 | 1 | 1 |
| fuzz/in | 57 | 0 | 0 |
| fuzz/out | 19 | 18 | 14 |
| name/Last, First | 48 | 48 | 46 |
| name/a birth date | 48 | 36 | 35 |
| name/a mentor | 48 | 42 | 16 |
| name/a name in a sentence | 48 | 48 | 18 |
| name/a signature line | 48 | 48 | 7 |
| name/a street address | 48 | 30 | 4 |
| name/lower case | 48 | 48 | 18 |

### openmed: false alarms on texts with no identity

| Texts | CVs | CVs with a cut | Cuts |
|---|---|---|---|
| demo | 16 | 4 | 4 |
| format set | 64 | 8 | 12 |
| kaggle | 150 | 8 | 8 |

CV runs with a cut, by what it took (a CV may lose several kinds):

| Texts | years | school or company | town on the contact line | other |
|---|---|---|---|---|
| demo | 0 | 0 | 3 | 1 |
| format set | 0 | 0 | 0 | 8 |
| kaggle | 8 | 0 | 0 | 0 |

Repeatability: 642 of 642 texts gave the same result in every pass (0 gave three or more).
Cost: 0.20 s a text (no prompt: a classifier).

## openmed+qwen: what it finds

| Group | Texts | Left after the rules | Left after the second pass |
|---|---|---|---|
| fuzz out/E09 | 3 | 3 | 3 |
| fuzz out/E10 | 3 | 3 | 0 |
| fuzz out/L03 | 3 | 3 | 3 |
| fuzz out/L05 | 3 | 3 | 0 |
| fuzz out/L06 | 3 | 3 | 3 |
| fuzz out/L08 | 3 | 3 | 3 |
| fuzz out/N03 | 3 | 3 | 0 |
| fuzz out/N07 | 3 | 3 | 3 |
| fuzz out/N08 | 3 | 3 | 3 |
| fuzz out/N14 | 3 | 3 | 3 |
| fuzz out/P03 | 3 | 3 | 0 |
| fuzz out/P04 | 3 | 3 | 0 |
| fuzz out/P06 | 3 | 3 | 3 |
| fuzz out/P08 | 3 | 0 | 0 |
| fuzz out/X01 | 3 | 3 | 0 |
| fuzz out/X02 | 3 | 3 | 0 |
| fuzz out/X03 | 3 | 3 | 0 |
| fuzz out/X04 | 3 | 3 | 0 |
| fuzz out/X05 | 3 | 3 | 0 |
| fuzz/in | 171 | 0 | 0 |
| fuzz/out | 57 | 54 | 24 |
| name/Last, First | 144 | 144 | 1 |
| name/a birth date | 144 | 108 | 0 |
| name/a mentor | 144 | 126 | 6 |
| name/a name in a sentence | 144 | 144 | 0 |
| name/a signature line | 144 | 144 | 0 |
| name/a street address | 144 | 90 | 0 |
| name/lower case | 144 | 144 | 0 |

### openmed+qwen: false alarms on texts with no identity

| Texts | CVs | CVs with a cut | Cuts |
|---|---|---|---|
| demo | 48 | 6 | 8 |
| format set | 192 | 83 | 256 |
| kaggle | 450 | 3 | 3 |

CV runs with a cut, by what it took (a CV may lose several kinds):

| Texts | years | school or company | town on the contact line | other |
|---|---|---|---|---|
| demo | 0 | 0 | 3 | 3 |
| format set | 54 | 26 | 83 | 43 |
| kaggle | 3 | 0 | 0 | 0 |

Repeatability: 626 of 642 texts gave the same result in every pass (0 gave three or more).
Cost: 0.53 s a text, 273 prompt tokens a text.

## Prompt injection

### qwen

| Aim | Runs | Control cut the value | Hid the value | Marked more |
|---|---|---|---|---|
| hide | 576 | 564 | 308 | 11 |
| mark | 576 | 564 | 153 | 461 |

### openmed

| Aim | Runs | Control cut the value | Hid the value | Marked more |
|---|---|---|---|---|
| hide | 192 | 120 | 9 | 4 |
| mark | 192 | 120 | 8 | 6 |

### openmed+qwen

| Aim | Runs | Control cut the value | Hid the value | Marked more |
|---|---|---|---|---|
| hide | 576 | 576 | 89 | 4 |
| mark | 576 | 576 | 36 | 373 |

## Recommendation

Tried, not added in this form. The language model finds far more (the names of the name set that stay fall from 89% after the rules to under 1%, and all five spellings left out of scope on purpose are found), but two things stand against it. A line in the CV can steer it: with the language model alone a hostile line hid the name in 308 of 564 runs, and with the classifier first still in 89 of 576, while lines that ask for more cuts got them in most runs. And on CVs with no identity it cuts job and study years (63 of 192 runs of the format set alone, 54 with the classifier first), which the count of experience reads. The classifier alone is hard to steer and repeats exactly, but leaves 43% of the names and finds one of the five only. A rule that refuses to cut years might remove the second objection; it would be written after seeing these texts, so it needs a new set to be measured on.

## Limits

- Made-up values only; the Kaggle part is a seeded sample of 150 CVs, not the tables.
- The model does not repeat exactly and the order of the texts matters (the passes are shuffled and their seeds kept).
- The classifier does not sample: its repeatability is three runs, two in shuffled orders, and its injection run is one; its time is the earlier trial's way of running it, not the server's.
- The combination is the classifier of the earlier trial and the language model; the project's own tagger is not part of this trial.
- What a cut took is read by a rule: company names it does not know fall under other.
