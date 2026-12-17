# KV cache type and flash attention

Three settings of the model server, each run on its own after a restart (`eval/kv_cache.py`): the server of today, flash attention on with an f16 cache, and flash attention on with a q8_0 cache. Dev side only, the plain judge in the order the application uses, repeat 2.

## What the server ran with

| Setting | Flash attention | Cache type | At load (LLM) | Load log |
|---|---|---|---|---|
| default | false | unset | Enabled  | load request="{Operation:commit LoraPath:[] Parallel:1 BatchSize:512 FlashAttention:Enabled KvSize:8192 KvCacheType: NumThreads:10 GPULayers:37[ID:GPU-c10de4bc-; "kv cache" device=CUDA0 size="1.1 GiB" |
| fa_f16 | true | f16 | Enabled f16 | load request="{Operation:commit LoraPath:[] Parallel:1 BatchSize:512 FlashAttention:Enabled KvSize:8192 KvCacheType:f16 NumThreads:10 GPULayers:37[ID:GPU-c10de4; "kv cache" device=CUDA0 size="1.1 GiB" |
| fa_q8 | true | q8_0 | Enabled q8_0 | load request="{Operation:commit LoraPath:[] Parallel:1 BatchSize:512 FlashAttention:Enabled KvSize:8192 KvCacheType:q8_0 NumThreads:10 GPULayers:37[ID:GPU-c10de; "kv cache" device=CUDA0 size="612.0 MiB" |

## Memory and speed

| Setting | qwen3:8b MiB | OCR MiB | Prompt tokens/s | Answer tokens/s | Seconds a CV |
|---|---:|---:|---:|---:|---:|
| default | 6308 | 9608 | 1623 | 50.4 | 3.74 |
| fa_f16 | 6308 | 9522 | 1644 | 50.3 | 3.89 |
| fa_q8 | 5800 | 9297 | 1583 | 40.3 | 3.56 |

## OCR reading of image-only PDFs

| Setting | PDFs | Errors | Word match | Line recall | Seconds |
|---|---:|---:|---:|---:|---:|
| default | 12 | 0 | 0.9987 | 0.8879 | 11.4 |
| fa_f16 | 12 | 0 | 0.9987 | 0.8795 | 14.3 |
| fa_q8 | 12 | 0 | 0.9987 | 0.8712 | 11.9 |

## Quality

| Setting | nDCG@5 | Range | P@5 | R@5 | Probes | Format set |
|---|---:|---|---:|---:|---|---:|
| default | 0.988 | 0.978-0.996 | 0.877 | 0.779 | 46/58 | 564/576 |
| fa_f16 | 0.988 | 0.978-0.996 | 0.877 | 0.779 | 46/58 | 564/576 |
| fa_q8 | 0.979 | 0.955-0.996 | 0.877 | 0.779 | 46/58 | 566/576 |

Cells with another status than the default:

- fa_f16: ranking 0 of 888, format 0 of 240, probes 0 of 29.
- fa_q8: ranking 18 of 887, format 1 of 240, probes 0 of 29.

## Decision (rule fixed before the first run)

- fa_f16: nDCG@5 +0.000, format cells lost 0 (a negative number is a gain), probes lost 0, OCR word match -0.0000, errors 0: quality holds; seconds a CV -3.92% faster: **stays out**.
- fa_q8: nDCG@5 -0.009, format cells lost -2 (a negative number is a gain), probes lost 0, OCR word match -0.0000, errors 0: quality holds; seconds a CV +4.97% faster: **stays out**.

## Reading

Reading (2026-12-17, one run of each setting after a restart):
- Flash attention was already on. With the variables unset the server logs `FlashAttention:Enabled` for qwen3:8b, so `fa_f16` is the same setting by another name. It is a control: it changed 0 of 888 ranking cells, 0 of 240 format cells and 0 of 29 probe cells, and its seconds a CV differ from the default by 3.9% with nothing changed. That is the size of the run-to-run noise in time.
- q8_0 halves the cache (1.1 GiB to 612 MiB) and takes 508 MiB off the language model (6308 to 5800 MiB) and 311 MiB off the OCR model. The OCR model reads the same: no error, the same word match (0.9987) on 12 image-only PDFs.
- Quality holds by the rule fixed in advance: nDCG@5 0.979 against 0.988 (inside both ranges, -0.009 under the 0.02 margin), the format set 566 against 564 of 576, probes 46 of 58 both. But q8_0 is a real change of answers where `fa_f16` is not: 18 of 887 ranking cells have another status (2%).
- Speed does not clear the bar: seconds a CV 3.56 against 3.74, 4.97% faster, a hair under the 5% fixed in advance and no more than the 3.9% by which the identical control moved the other way. Writing an answer is slower (40 against 50 tokens/s), the prompt about the same (1583 against 1623 tokens/s), and a CV's judgement is mostly prompt.
- Decision: no change. q8_0 is not adopted. The memory it frees is not what is short: the two models do not fit together at any window and the language model alone fits a window of 32768 (`vram_budget.md`). The server keeps both variables unset, so the judgement stamp, the Compose file and the README stay as they are.
- Limits: one machine and one server version (Ollama 0.24.0); one run of each setting, so the time of a CV has a noise of about 4%; dev side only; q4_0 and other cache types were not tried.
