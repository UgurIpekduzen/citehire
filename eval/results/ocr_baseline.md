# CV reading baseline (OCR)

Measured on 2026-11-11 on the local machine: DeepSeek-OCR through Ollama
0.24.0, qwen3:8b for the structuring in the swap part, RTX 3060 12 GB,
WSL2 with 10 GB of memory, Intel Core i7-12700F. Every number has its
sample size next to it.

Commands to reproduce (all need `task up` and the GPU):
`task eval-ocr -- --part accuracy --per-cell 10 --repeat 2`,
`task eval-ocr -- --part real --count 30`,
`task eval-ocr -- --part swap --count 6 --repeat 2`.

## Accuracy on synthetic pages

The pages are drawn from a text we hold (eval/ocr_cases.py), so the right
answer is known. 7 conditions in 2 languages, 10 pages per cell, each page
read twice: 140 pages, 280 reads. The brackets are 95% bootstrap
intervals over the 10 pages of a cell.

- Token F1: the match of the words as a bag; reading order does not count.
- Line recall: the share of source lines found word for word (ignoring
  case and spacing). This is the number that matters here: a quote from a
  CV must be found verbatim in the text, or the answer is dropped.

| Condition | Token F1 en | Token F1 tr | Line recall en | Line recall tr |
|---|---|---|---|---|
| clean | 0.995 | 0.995 | 0.975 | 0.975 |
| columns (two columns) | 0.997 | 0.989 | 0.992 | 0.950 |
| scan (light tilt, blur, noise) | 0.995 | 1.000 | 0.975 | 1.000 |
| small text | 0.993 | 0.997 | 0.967 | 0.992 |
| lowres (75 dpi) | 0.993 | 1.000 | 0.967 | 1.000 |
| tiny text (about 5 pt) | 0.984 | 0.992 | 0.933 | 0.917 |
| rough (heavy tilt, blur, noise) | 0.967 | 0.994 | **0.825** | 0.975 |

- Reading is good at the word level (every cell 0.967 or higher) and
  weaker for verbatim lines: even the clean pages lose about 2.5% of the
  lines, and the rough English pages lose 17.5% (interval 0.775-0.875).
  A single wrong character makes a line fail a verbatim check.
- The same text came back on both reads for 139 of the 140 pages
  (temperature 0).
- The first pilot, with only the first four conditions and one page per
  cell, scored 1.000 everywhere: those conditions are too easy to tell
  readers apart, so tiny, lowres and rough were added before the main run.
- The pages are synthetic: one font family, plain layouts. This does not
  say how the model does on real CV layouts.

## Real CVs: time and failures

A seeded random sample (seed 0) of the real resume PDFs in data/raw. They
have no known text, so no accuracy is measured on them, and nothing of
their text is printed or kept. One read each, 30 CVs.

| Measure | Value |
|---|---|
| Read / failed | 30 / 0 |
| Seconds per CV (one page each) | mean 6.6, median 5.5, range 3.0-16.8 |
| Words per CV | median 392, range 136-1432 |
| CVs with a text layer | 0 of 30 (0 of 150 in a first survey) |

All the real PDFs of this dataset are single images, so the text-layer
shortcut never applies to them and every page goes through the OCR model.

## Cost of the model swap

OCR and qwen3:8b do not fit into memory together, so Ollama swaps them.
Reading and structuring 6 real CVs, one CV at a time against all six with
the OCR model loaded once. 2 runs of each.

| Way | Seconds per CV, mean | Range |
|---|---|---|
| One by one (read, structure, read, ...) | 42.0 | 41.4-42.6 |
| Batch (read all, unload, structure all) | 33.1 | 32.3-33.9 |

The batch saves about 9 s per CV (21%). With 2 runs of 6 CVs the ranges
are narrow but the sample is small. Most of the time is the structuring
(one model call per section), not the reading: about 26 of the 33 s.

## Limits and notes

- No accuracy on real scans: that needs a hand-transcribed sample, which
  is personal data and has to be made locally.
- One machine, one model build. The swap time was about 15 s in an
  earlier measurement (17.4 s per read after qwen, CITE-170) and about 5 s
  in a later one (7.7 s per read), before and after a BIOS update and a
  kernel update; the cause was not separated. The batch result above was
  measured after both.
- Crash records of the WSL machine during this work pointed to a hardware
  fault of the processor (machine check), not to memory; no crash happened
  during these runs.
