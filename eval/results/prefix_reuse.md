# Prompt order and prefix reuse

Measured on 2026-12-17 with Ollama 0.24.0 and qwen3:8b, one parallel request. The same 69 calls were sent in two orders: requirement first, the order of the application (rules, requirement, CV, the sentence of years), and CV first (rules, CV, requirement, the sentence of years). `Evaluated` is the number of prompt tokens the server says it evaluated; if it reused the start of the previous prompt, those tokens are not counted. Times are means. A call is the first of its CV when the previous prompt was about another CV, and a following call when the previous prompt was the same CV with another requirement. The short CVs are from the golden set; a long CV is all the CVs of a posting written one after the other, 2 times over (the timing depends on the length, not on the sense).

| CVs | Order | Calls | n | Evaluated tokens | Prompt time (ms) | Wall time (s) |
|---|---|---|---|---|---|---|
| short | requirement_first | first of a CV | 8 | 382 | 54 | 0.55 |
| short | requirement_first | following | 40 | 386 | 55 | 0.53 |
| short | cv_first | first of a CV | 8 | 382 | 52 | 0.51 |
| short | cv_first | following | 40 | 386 | 40 | 0.51 |
| long | requirement_first | first of a CV | 3 | 1189 | 470 | 1.03 |
| long | requirement_first | following | 18 | 1196 | 478 | 1.11 |
| long | cv_first | first of a CV | 3 | 1189 | 470 | 1.09 |
| long | cv_first | following | 18 | 1196 | 40 | 0.57 |

## Control: the same prompt twice

| Order | Turn | Evaluated tokens | Prompt time (ms) |
|---|---|---|---|
| requirement_first | 1 | 384 | 53 |
| requirement_first | 2 | 384 | 18 |
| cv_first | 1 | 384 | 53 |
| cv_first | 2 | 384 | 18 |

Cells with another status in the two orders: 8 of 69. The statuses are the model's own answers, before the checks the application adds; whether the ranking moves is measured with `task eval-match`.

## Quality in the CV-first order (measured, not adopted)

The application's prompt was changed to the CV-first order for one run of each measure below and then put back, because the quality did not hold. Same dev side, same 13 postings, 2 repeats for the ranking; the format set judges every shape twice.

| Measure | Requirement first | CV first |
|---|---|---|
| Ranking nDCG@5 (`task eval-match`) | 0.988 (0.978-0.996), two runs with the same numbers | 0.975 (0.958-0.989) |
| P@3, P@5, P@10 | 0.974, 0.877, 0.612 | 1.000, 0.877, 0.608 |
| Statuses over 280 CVs (met, unknown, partial, not met) | 673, 888, 137, 78 | 766, 831, 112, 67 |
| Same status on each repeat | 885 of 888 | 887 of 888 |
| Format set, judgements as expected (short, standard, noisy, mixed; each of 144) | 140, 142, 142, 142 | 140, 142, 140, 142 |

The ranking moved by 0.013, inside the intervals but in the wrong direction, and the model said "met" 93 times more (14%): the order changes how generous it is. The one format cell lost is a skill named in a bullet, read as not mentioned in the noisy shape, in both repeats. The judge had been checked in the other order with many measures (shape, reorder, years, the red team, fairness), which a new order would ask to be run again. The gain in time is real only for long CVs, so the order stays as it was.

## Limits

- One machine, one server version, one model; the cache of the server may behave otherwise with more parallel requests.
- The calls here follow each other for one CV, as the judgement sends them; a pool judged in parallel would not share a cache this way.
- The sentence of years follows the requirement in the CV-first order, so a requirement of years does not break the shared start.
