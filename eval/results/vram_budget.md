# VRAM bill of the context window

Measured on 2026-12-17 with Ollama 0.24.0 on a GPU of 12288 MiB (749 MiB in use with nothing loaded). Each row is 3 loads from nothing (the model is dropped first). `size` is what Ollama reports for the model; `in GPU` is the part of it in GPU memory; `GPU rise` is `nvidia-smi` after the load minus before it. Numbers are MiB, mean with lowest and highest.

Server settings read from its start-up log: parallel requests 1, models kept at once 1, flash attention false, cache type default (16-bit). The configured window is 8192 tokens.

| Model | Window | Context reported | Size | In GPU | GPU rise | KV by formula |
|---|---|---|---|---|---|---|
| qwen3:8b | 4096 | 4096 | 5728 (5728-5728) | 5728 (5728-5728) | 5520 (5510-5533) | 576 |
| qwen3:8b | 8192 | 8192 | 6308 (6308-6308) | 6308 (6308-6308) | 6079 (6009-6133) | 1152 |
| qwen3:8b | 16384 | 16384 | 7484 (7484-7484) | 7484 (7484-7484) | 7269 (7267-7272) | 2304 |
| qwen3:8b | 32768 | 32768 | 9812 (9812-9812) | 9812 (9812-9812) | 9599 (9598-9600) | 4608 |
| deepseek-ocr | 4096 | 4096 | 9282 (9282-9282) | 9282 (9282-9282) | 8892 (8889-8894) | 240 |
| deepseek-ocr | 8192 | 8192 | 9608 (9608-9608) | 9608 (9608-9608) | 9222 (9220-9225) | 480 |
| deepseek-ocr | 16384 | 8192 | 9608 (9608-9608) | 9608 (9608-9608) | 9219 (9216-9220) | 960 |
| deepseek-ocr | 32768 | 8192 | 9608 (9608-9608) | 9608 (9608-9608) | 9220 (9215-9225) | 1920 |

## KV cache per token

| Model | Measured MiB per 1000 tokens | Formula MiB per 1000 tokens | Weights and buffers at window 0 (MiB) |
|---|---|---|---|
| qwen3:8b | 142.5 | 140.6 | 5144 |
| deepseek-ocr | 79.6 | 58.6 | 8956 |

The line is fitted through the windows that sit wholly in the GPU and that the server really gave (a window above the model's own limit is cut to it, as the context column shows). A window that spills into main memory is left out and listed below.
Windows that did not sit wholly in the GPU: none.

## Is the cache taken at load or on use?

After a prompt of 7372 words in a window of 8192 the GPU memory changed by +10 MiB (the model's size in GPU 6308 MiB).

## Do the two models fit together?

The GPU has 11539 MiB free with nothing loaded. The sum is worked out from the measured sizes in GPU, not tried (the server keeps one model).

| Language model window | OCR window | Sum (MiB) | Left (MiB) | Fits |
|---|---|---|---|---|
| 4096 | 4096 | 15010 | -3471 | no |
| 4096 | 8192 | 15336 | -3797 | no |
| 8192 | 4096 | 15590 | -4051 | no |
| 8192 | 8192 | 15916 | -4377 | no |
| 16384 | 4096 | 16766 | -5227 | no |
| 16384 | 8192 | 17092 | -5553 | no |
| 32768 | 4096 | 19094 | -7555 | no |
| 32768 | 8192 | 19420 | -7881 | no |

## Reading

- The formula holds for the language model: 142.5 MiB measured against 140.6 for each 1000 tokens, 1.4% apart. At the configured window of 8192 tokens the model takes 6308 MiB, of which the KV cache is 1152 (18%) and the weights and compute buffers the rest.
- The cache is taken when the model loads, not when a prompt fills it: a prompt of 7372 words changed the GPU memory by 10 MiB.
- The OCR model is mostly weights, 9282 to 9608 MiB in all, and its window is cut to 8192 whatever is asked. Its KV figure rests on two windows only and is 36% over the formula, which is made for plain attention; treat it as a rough number.
- The two models do not fit together at any window. The smallest pair is 15010 MiB against 11539 free. Even with no KV cache at all, the pair at the configured windows would be about 14100 MiB. So the cache is not why they swap, and a cache kept in 8 bits (half the size) would give back only about 576 MiB at 8192: the swap stays whatever the cache type.
- Memory is not what limits the window: with the OCR model dropped, the language model alone would fit 16384 tokens in 7484 MiB and 32768 in 9812 MiB. The window of 8192 is a choice made for a fixed, verified limit; speed and quality at a larger window were not measured here.
- `nvidia-smi` shows 210 to 390 MiB less of a rise than the size Ollama reports; the sums above use Ollama's number.

## Limits

- One machine, one Ollama version; the sizes move with the version and the driver.
- The number of parallel requests and the cache type were read, not varied: a change needs a restart of the server.
- The sum for the two models is arithmetic. A real load of both needs `OLLAMA_MAX_LOADED_MODELS` of 2, and the compute buffers of the second model may not add the way weights do.
