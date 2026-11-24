# Traces of a CV in transit

Made-up CVs (Faker identity values) sent to `POST /cvs/file` over stores in a temporary folder, with a stand-in for the OCR model (`eval/transit_leaks.py`). No model ran. Made-up data only.

| CV | status | files written | files scanned | findings |
|---|---|---|---|---|
| classic | 200 | 0 | 2 | 0 |
| labeled | 200 | 0 | 2 | 0 |
| turkish | 200 | 0 | 2 | 0 |
| two_phones | 200 | 0 | 2 | 0 |
| classic (control: a leak on purpose) | 200 | 1 | 3 | 5 |

## Files opened for writing during the request

Seen by an audit hook of the interpreter, so only writes made by Python code. The two databases are written by the SQLCipher library (C code) and do not show here; they are covered by the scan of every file in the run folder instead.

| file kind | owner only |
|---|---|
| run folder: tmpcrv0qjez | yes |

## Findings

- classic (control: a leak on purpose): file, run folder: tmpcrv0qjez: identity value
- classic (control: a leak on purpose): file, run folder: tmpcrv0qjez: CV body
- classic (control: a leak on purpose): write, run folder: tmpcrv0qjez: opened for writing
- classic (control: a leak on purpose): after erasure, run folder: tmpcrv0qjez: identity value
- classic (control: a leak on purpose): after erasure, run folder: tmpcrv0qjez: CV body

## The OCR server, looked at by hand (2026-11-24)

Not a part of the automatic run: it needs the container and the GPU. A page image with a random made-up string was read through `ocr.recognise_page` (the model read it back, so the image did reach it). Afterwards the string was searched for in the whole model folder (`/root/.ollama`) and in `/tmp` of the container: 0 files. No file of the model folder or `/tmp` was written in the ten minutes after the request. The 113-byte files in `/tmp` are GGUF headers (model probing), not page data. The compose file sets no debug logging (`OLLAMA_DEBUG` is not set), so the server logs the request line only: time, status, address and path.

Limit of this check: the log file of the container holds a NUL byte (probably from a machine crash), so `docker logs` stops before the recent lines and the string could not be searched in the log itself. A fresh container (`task down`, `task up`) starts a clean log.

## What this does not cover

- The memory of the API process and the swap file: a CV is held as Python bytes and strings until they are freed, and freed memory is not wiped. A program with the owner's rights can read the process memory and the owner-only files alike, so this is not closed by a change here.
- A program on the same machine that reads the loopback or the owner's files (the files are owner-only; the connection is plain HTTP on 127.0.0.1).
- Files of the browser (its cache or downloads) and of the operating system.
