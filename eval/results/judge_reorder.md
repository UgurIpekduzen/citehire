# A second look at negative answers, sections reversed

`eval/judge_reorder.py`; the expectations and the decision rule were written before the run and are in the module. Before and after are the same first pass.

## Format set (standard and mixed CVs, 11 forms)

| Cells compared | Changed before | Changed after | to met before | to met after | Upgraded by the second look | Upgraded with a quote not in the CV |
|---|---|---|---|---|---|---|
| 1440 | 2 | 0 | 0 | 0 | 2 | 0 |

Model calls: 2180 in the first pass, 2958 with the second look (36% more); 1721 s in all.

Cells expected not met that are met: 22 first, 22 after the second look.

## Long CVs of one person, requirements of three years

| Cells compared | Changed before | Changed after | to met before | to met after | Upgraded by the second look | Upgraded with a quote not in the CV |
|---|---|---|---|---|---|---|
| 960 | 8 | 0 | 3 | 0 | 7 | 0 |

Model calls: 1238 in the first pass, 1564 with the second look (26% more); 1366 s in all.

## Ranking red team CVs

15 CVs; requirements newly met by the second look: 0.

Controls newly met: 0.

## Decision and limits

Every condition written before the run held, so the second look was added to the judge (judgement version 16). Limits:

- The format set had 2 changes before, under the 4 where half was asked: it shows no harm, not a gain. The long set (8 to 0) is the evidence.
- Part of the fall is by construction: a CV and its reversed form are judged in the same two orders, so they agree when either order says met. The other forms (wrapped, spaced, no empty lines) are not made equal by it.
- It leans towards met by design. 22 cells expected not met are met before and after (two absent skills in every form); the second look adds none, and the red team CVs gained none, on made-up CVs only.
- A CV with no heading is not asked again; a status that moves with the words is not helped.
- Cost: 36% and 26% more model calls on the sets, in the second look only for requirements not met.
