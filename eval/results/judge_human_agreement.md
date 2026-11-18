# Judge agreement with a person

The judge (`gemini-3.8-flash`) scored 20 generated items 3 times each; a person scored the same items by hand. Minimum kappa 0.6. The judge reached the minimum kappa on all three criteria with the person's scores. The lower end of the interval is below the minimum for support, answer: with 20 items the estimate reaches the minimum but the data do not rule out a lower kappa.

Method: model suggestion, human-corrected. The judge is accepted as checked by a person, with the limits below.

| Pair | Criterion | n | Same score | Kappa [95% interval] |
|---|---|---|---|---|
| the person and the judge | support | 17 | 14 | 0.68 [0.33, 1.00] |
| the person and the judge | faithfulness | 17 | 16 | 0.89 [0.63, 1.00] |
| the person and the judge | answer | 20 | 18 | 0.81 [0.49, 1.00] |
| the person and the model's scores | support | 16 | 13 | 0.66 [0.29, 1.00] |
| the person and the model's scores | faithfulness | 16 | 16 | 1.00 [1.00, 1.00] |
| the person and the model's scores | answer | 19 | 18 | 0.91 [0.65, 1.00] |
| the model's scores and the judge | support | 16 | 14 | 0.79 [0.48, 1.00] |
| the model's scores and the judge | faithfulness | 16 | 15 | 0.87 [0.61, 1.00] |
| the model's scores and the judge | answer | 19 | 18 | 0.90 [0.63, 1.00] |

## How the person's scores were made

The person scored the first item alone. For the other 19 items another model's suggestion was shown and the person confirmed it or gave a score of their own: 9 of 19 were changed (J027, J028, J029, J030, J032, J033, J036, J039, J041). This is a person who checked a model's scores, not one who scored from nothing; seeing a suggestion pulls the scores toward it, so the agreement of the person with that kind of model may read higher than a blind scoring would give.

## Where the person and the judge differ

| Item | Criterion | Person | Judge |
|---|---|---|---|
| J029 | answer | 1 | 2 |
| J032 | support | 1 | 0 |
| J032 | faithfulness | 1 | 0 |
| J036 | answer | 0 | 2 |
| J037 | support | 2 | 1 |
| J040 | support | 2 | 1 |

## Limits

- Twenty items, one person: the intervals are wide.
- The items are generated, each with a known flaw or none, so every score occurs more often than in real answers.
- The suggestion came from a model of the same provider as the judge.
- A criterion with few items (those scored on `answer` only) has a very wide interval.
