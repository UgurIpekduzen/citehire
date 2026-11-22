# Name tagger: processor and GPU

464 made-up CVs after the identity rules, sent one at a time to the tagger server (threshold 0.9), first request not counted.

| Device | Mean | Median | 95th percentile | GPU memory used after |
|---|---|---|---|---|
| cpu | 0.140 s | 0.112 s | 0.370 s | 9972 MiB |
| cuda | 0.026 s | 0.024 s | 0.053 s | 8242 MiB |

The memory column is the whole GPU: the run on the processor was made while the reading model was loaded, so its figure is not the tagger's (the tagger on the GPU holds about 1.3 to 1.4 GB: moments 4 to 6 below).

Text after the cuts differs on 0 of 464 CVs.

## Memory next to the language models

| Moment | GPU memory used | Held by Ollama (in VRAM / size) |
|---|---|---|
| 1 idle, no tagger | 818 MiB | none |
| 2 qwen3:8b loaded, no tagger | 6917 MiB | qwen3:8b 6.61 / 6.61 GB |
| 3 then deepseek-ocr loaded, no tagger | 10033 MiB | deepseek-ocr:latest 10.07 / 10.07 GB |
| 4 idle again, no tagger | 759 MiB | none |
| 5 tagger on GPU, loaded, idle | 2039 MiB | none |
| 6 tagger on GPU after 464 texts | 2156 MiB | none |
| 7 tagger on GPU + qwen3:8b loaded | 8260 MiB | qwen3:8b 6.61 / 6.61 GB |
| 8 tagger on GPU, then deepseek-ocr loaded | 11356 MiB | deepseek-ocr:latest 10.07 / 10.07 GB |

## Limits

- One machine (RTX 3060, 12 GB), one run for each device.
- Made-up CVs; the length of a real CV and the load of a real day differ.
- Seconds include the local HTTP round trip.
