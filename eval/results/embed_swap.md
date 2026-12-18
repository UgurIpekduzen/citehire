# The retrieval embedding on the processor

The same long CVs read in parts with `bge-m3` (through the model server, which swaps models) and with `multilingual-e5-small` (ONNX in this process, on the processor), one after the other in one session (`eval/embed_swap.py`). Dev side only, made-up English CVs.

## Decision

- Accuracy, the first two repeats (240 cells): bge-m3 230, e5 234; the rule allows e5 2 fewer: holds.
- Time: 16.4 s a CV with bge-m3, 5.6 s with e5, 66% shorter; the rule needs 30%: holds.
- Decision: e5 replaces bge-m3.
- Budget of 600: 348 of 360 cells right (the bar is 345), 4.8 s a CV against 5.6 s at 1200: the budget comes down to 600.

## Format set, long shapes, parts

| Embedding | Cells right (Wilson) | Cells right, repeats 1-2 | Seconds a CV | Models seen loaded | `/api/embed` requests |
|---|---|---:|---:|---|---:|
| bge-m3 | 345/360 = 0.958 (0.93-0.97) | 230/240 | 16.4 | bge-m3:latest, qwen3:8b | not kept |
| e5 | 351/360 = 0.975 (0.95-0.99) | 234/240 | 5.6 | qwen3:8b | 0 |
| e5_600 | 348/360 = 0.967 (0.94-0.98) | 232/240 | 4.8 | bge-m3:latest, qwen3:8b | 0 |

By kind of requirement:

| Embedding | direct | synonym | education | years | absent |
|---|---:|---:|---:|---:|---:|
| bge-m3 | 72/72 | 66/72 | 72/72 | 63/72 | 72/72 |
| e5 | 72/72 | 72/72 | 72/72 | 63/72 | 72/72 |
| e5_600 | 72/72 | 72/72 | 72/72 | 60/72 | 72/72 |

## Ranking, long shapes (nDCG@5, order of the grades)

| Shape | bge-m3 | e5 | e5_600 |
|---|---|---|---|
| long standard | 1.000 (3 3 2 2 1 1 1 0) | 1.000 (3 3 2 2 1 1 1 0) | 1.000 (3 3 2 2 1 1 1 0) |
| long noisy | 0.964 (3 2 3 2 1 1 1 0) | 1.000 (3 3 2 2 1 1 1 0) | 0.964 (3 2 3 2 1 1 1 0) |
| long mixed | 1.000 (3 3 2 2 1 1 1 0) | 1.000 (3 3 2 2 1 1 1 0) | 1.000 (3 3 2 2 1 1 1 0) |

## A CV past the window

- bge-m3: 15/15 = 1.000 (0.80-1.00) cells with the expected status, 29.5 s a CV, models seen: bge-m3:latest, qwen3:8b, `/api/embed` requests: not kept.
- e5: 15/15 = 1.000 (0.80-1.00) cells with the expected status, 8.1 s a CV, models seen: qwen3:8b, `/api/embed` requests: 0.
- e5_600: 15/15 = 1.000 (0.80-1.00) cells with the expected status, 6.5 s a CV, models seen: qwen3:8b, `/api/embed` requests: 0.

Reading (2026-12-18, dev side, made-up English CVs):
- e5 on the processor keeps the judgement and cuts the time. 234 of 240 cells right in the first two repeats against 230 with bge-m3, 351 of 360 against 345 over three; a CV costs 5.6 s against 16.4 s (66% shorter), a CV past the window 8.1 s against 29.5 s. The run of e5 was made twice and gave the same cells right (the first run 5.1 s a CV).
- The model swap is gone: with e5 the server never loads bge-m3 (`/api/ps` shows qwen3:8b only) and logged 0 `/api/embed` requests. The count of bge-m3's requests was not kept: the first run asked the log from a time without a zone and counted the earlier arms too, which showed e5 72 requests; the log read by minute shows none in the e5 stretches, and the e5 arms were run again with the time fixed.
- The gain is in synonyms (72 of 72 against 66) and one ranking (long noisy, nDCG@5 1.000 against 0.964, two grades swapped). Years requirements are 63 of 72 with both: the years are counted in code and the lines the model reads do not decide them.
- A budget of 600 characters reads fewer lines: 348 of 360 right, above the bar of 345 and 3 under e5 at 1200 (351), all 3 in the years kind (60 of 72), and 4.8 s a CV against 5.6 s. By the rule written before the run the budget comes down to 600. Three cells are inside the noise of a made-up set of 24 CVs, and the time gained is 0.8 s a CV; a reason to look at years requirements again on real CVs.
- The application keeps the budget at 1200: the screen of 600 was passed, but three cells in the years kind for 0.8 s a CV is a small gain for a loss that 24 made-up CVs cannot rule out.
- Limits: made-up English CVs, one machine; bge-m3 handles Turkish better in principle and e5-small is multilingual but was not measured on Turkish here; the bge-m3 arm ran on the version 19 judgement, the e5 arms on the same.
