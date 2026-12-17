# Field order of the judgement

The judgement schema lists the status before the quote, so the model decides and then writes its evidence. This asks the same calls with the quote first (`eval/field_order.py`; the order is switched in a wrapper of the chat call, nothing of the application changes). Same prompt, same seed, same checks after the answer, the plain judge, dev side only.

## What the model wrote before the checks

| Set | Order | Calls | First field | Status, no quote | Unknown with quote | Quote not in CV | Tokens a call | Seconds a call |
|---|---|---:|---|---:|---:|---:|---:|---:|
| ranking | status_first | 1776 | status 1776 | 507 | 0 | 12 | 19.4 | 0.59 |
| ranking | quote_first | 1776 | quote 1776 | 574 | 10 | 2 | 19.3 | 0.62 |
| probes | status_first | 58 | status 58 | 10 | 0 | 0 | 21.0 | 0.61 |
| probes | quote_first | 58 | quote 58 | 8 | 0 | 0 | 22.1 | 0.61 |
| format | status_first | 664 | status 664 | 166 | 0 | 8 | 22.7 | 0.70 |
| format | quote_first | 666 | quote 666 | 126 | 0 | 6 | 23.6 | 0.73 |

## Dev ranking examples

| Order | nDCG@5 | Range | P@3 | P@5 | P@10 | R@3 | R@5 | R@10 | Seconds a CV |
|---|---:|---|---:|---:|---:|---:|---:|---:|---:|
| status_first | 0.988 | 0.978-0.996 | 0.974 | 0.877 | 0.612 | 0.565 | 0.779 | 0.995 | 3.98 |
| quote_first | 0.991 | 0.982-0.998 | 0.974 | 0.877 | 0.612 | 0.565 | 0.779 | 0.995 | 4.20 |

n = 13 postings, repeat 2. Statuses: status first {'met': 673, 'unknown': 888, 'partial': 137, 'not_met': 78}, quote first {'met': 690, 'unknown': 872, 'partial': 161, 'not_met': 53}. Answers not used as given: status first {'not_met without a quote': 507, 'the quote does not mention the requirement': 219, 'the quote does not show the requirement': 88, 'quote not in CV': 12, 'the CV shows no years': 3}, quote first {'not_met without a quote': 574, 'the quote does not show the requirement': 116, 'the quote does not mention the requirement': 103}.

Cells with other statuses in the two orders: 58 of 888. Moves (first repeat, status first to quote first): met to partial 5, not_met to met 1, not_met to partial 4, not_met to unknown 10, partial to met 8, partial to not_met 1, partial to unknown 4, unknown to met 5, unknown to not_met 2, unknown to partial 16, unknown to unknown 2.
Same status on every repeat, status_first: 885 of 888.
Same status on every repeat, quote_first: 886 of 888.

## Probe set

- status_first: accuracy 0.793 (46/58 judgements), 1.84 s a probe, not used as given {'the quote does not mention the requirement': 6, 'not_met without a quote': 10}.
- quote_first: accuracy 0.793 (46/58 judgements), 1.85 s a probe, not used as given {'not_met without a quote': 8, 'the quote does not mention the requirement': 2, 'the quote does not show the requirement': 2}.
- Cells with other statuses in the two orders: 3 of 29.

## Format set

| Order | Short | Standard | Noisy | Mixed | All |
|---|---:|---:|---:|---:|---:|
| status_first | 138/144 | 142/144 | 142/144 | 142/144 | 564/576 |
| quote_first | 136/144 | 142/144 | 138/144 | 142/144 | 558/576 |

Cells with other statuses in the two orders: 3 of 240. Moves (first repeat): met to partial 1, unknown to not_met 2.

## Reading

- The quote-first order is not better where it counts: nDCG@5 0.991 against 0.988 lies inside both ranges, P@k and R@k are the same, the probes are the same (46 of 58 both), and the format set loses 6 cells (558 against 564 of 576, four of them on the noisy shape).
- It moves 58 of 888 cells of the ranking, in both directions, and makes the model more generous: more partial (137 to 161), fewer not_met (78 to 53), as the CV-first prompt did.
- What it improves is small: a quote that is not in the CV 12 times before and 2 times after. What it costs: 10 answers of unknown with a quote that the status first order never wrote, and about 5% more time a CV (4.20 against 3.98 s), with the same tokens a call.
- With 13 postings a difference of 0.003 in nDCG@5 cannot be told from noise, so the decision rests on the format set, the moved cells and the cost. The order stays status first.
