# Traces of a CV in transit

Made-up CVs (Faker identity values) sent to `POST /cvs/file` over stores in a temporary folder, with a stand-in for the OCR model (`eval/transit_leaks.py`). No model ran. Made-up data only.

| CV | status | files written | files scanned | findings |
|---|---|---|---|---|
| classic | 200 | 0 | 2 | 0 |
| labeled | 200 | 0 | 2 | 0 |
| turkish | 200 | 0 | 2 | 0 |
| two_phones | 200 | 0 | 2 | 0 |
| classic (control: a leak on purpose) | 200 | 1 | 3 | 4 |

## Files opened for writing during the request

Seen by an audit hook of the interpreter, so only writes made by Python code. The two databases are written by the SQLCipher library (C code) and do not show here; they are covered by the scan of every file in the run folder instead.

| file kind | owner only |
|---|---|
| run folder: tmphtjcggza | yes |

## Findings

- classic (control: a leak on purpose): file, run folder: tmphtjcggza: identity value
- classic (control: a leak on purpose): file, run folder: tmphtjcggza: CV body
- classic (control: a leak on purpose): after erasure, run folder: tmphtjcggza: identity value
- classic (control: a leak on purpose): after erasure, run folder: tmphtjcggza: CV body

## What this does not cover

- The OCR server (Ollama) is another process and receives the page images on purpose; what it keeps was not looked at here.
- The memory of the API process and the swap file.
- A program on the same machine that reads the loopback or the owner's files (the files are owner-only; the connection is plain HTTP on 127.0.0.1).
- Files of the browser (its cache or downloads) and of the operating system.
