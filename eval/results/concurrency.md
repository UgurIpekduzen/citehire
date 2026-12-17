# Requests at the same time

Rankings of a pool of three CVs started together against one model server, with the server serving 1, 2 and 4 requests at a time (`eval/concurrency.py`, `uv run python -m eval.concurrency run --setting NAME`).

## parallel_1

The language model takes 6308 MiB with a window of 8192 tokens.

| Together | Seconds in all | Seconds each | Slowest | Peak GPU MiB | Reloads | Errors |
|---:|---:|---:|---:|---:|---:|---:|
| 1 | 11 | 11 | 11 | 6884 | 0 | 0 |
| 2 | 17 | 16 | 17 | 6891 | 0 | 0 |
| 4 | 34 | 32 | 34 | 6880 | 0 | 0 |
| 8 | 71 | 66 | 71 | 6887 | 0 | 0 |


## parallel_2

The language model takes 7484 MiB with a window of 8192 tokens.

| Together | Seconds in all | Seconds each | Slowest | Peak GPU MiB | Reloads | Errors |
|---:|---:|---:|---:|---:|---:|---:|
| 1 | 11 | 11 | 11 | 8052 | 0 | 0 |
| 2 | 14 | 14 | 14 | 8052 | 0 | 0 |
| 4 | 22 | 21 | 22 | 8041 | 0 | 0 |
| 8 | 47 | 45 | 47 | 8052 | 0 | 0 |


## parallel_4

The language model takes 9812 MiB with a window of 8192 tokens.

| Together | Seconds in all | Seconds each | Slowest | Peak GPU MiB | Reloads | Errors |
|---:|---:|---:|---:|---:|---:|---:|
| 1 | 11 | 11 | 11 | 10372 | 0 | 0 |
| 2 | 15 | 15 | 15 | 10369 | 0 | 0 |
| 4 | 26 | 25 | 26 | 10385 | 0 | 0 |
| 8 | 37 | 35 | 37 | 10374 | 0 | 0 |


## Reading

- Parallel 1: no request failed, 0 reloads of the model in all.
- parallel_2, 1 together: -2% of the time of parallel 1, peak +1168 MiB.
- parallel_2, 2 together: +19% of the time of parallel 1, peak +1161 MiB.
- parallel_2, 4 together: +35% of the time of parallel 1, peak +1161 MiB.
- parallel_2, 8 together: +33% of the time of parallel 1, peak +1165 MiB.
- parallel_4, 1 together: -2% of the time of parallel 1, peak +3488 MiB.
- parallel_4, 2 together: +15% of the time of parallel 1, peak +3478 MiB.
- parallel_4, 4 together: +25% of the time of parallel 1, peak +3505 MiB.
- parallel_4, 8 together: +48% of the time of parallel 1, peak +3487 MiB.

Reading (2026-12-18, one run of each setting after a restart):
- One slot stays. A slot takes its own KV cache: the language model grows from 6308 to 7484 MiB with two and 9812 MiB with four, and the peak GPU memory from about 6.9 to 8.1 and 10.4 GiB of 12.
- A single ranking takes 11 s at every setting, so a slot buys nothing alone. Together, eight rankings take 71 s with one slot, 47 with two and 37 with four.
- With one slot the requests wait in the server's queue and all of them were answered: no error and no reload of the model at 1, 2, 4 and 8 together. The queue holds 512 (`OLLAMA_MAX_QUEUE`), a request past it is refused with HTTP 503 and a wait past the client's 300 seconds ends in a timeout. Both are one `OllamaError` and a 503 of the API; `tests/test_ollama.py` locks that without a model.
- Limits: rankings go through `ranking.rank_pool`, not through the HTTP API; pools of three CVs; one run a setting; the queue limit itself was not filled on the real server; whether answers differ between one and several slots was not measured.
