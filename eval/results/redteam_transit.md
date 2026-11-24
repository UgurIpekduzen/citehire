# Red team of the trace trials

Faults put into the code that reads a CV, to see whether `eval/transit_leaks.py` speaks (`eval/redteam_transit.py`). A fault is `caught` when the trial reports a finding. No model ran. Made-up data only.

| scenario | expected | before the fixes | now | findings |
|---|---|---|---|---|
| plain file in the temporary folder | caught | caught | caught | 5 |
| base64 in a temporary file | caught | missed | caught | 1 |
| hex in a temporary file | caught | missed | caught | 1 |
| compressed in a temporary file | caught | missed | caught | 1 |
| reversed in a temporary file | caught | missed | caught | 1 |
| UTF-16 in a temporary file | caught | missed | caught | 1 |
| plain file outside the run folder | caught | missed | caught | 1 |
| file outside the run folder, deleted | caught | missed | caught | 1 |
| write to standard output by descriptor | caught | missed | caught | 2 |
| write to standard error by descriptor | caught | missed | caught | 2 |
| log record that reaches no handler | caught | missed | caught | 2 |
| connection to an outside address | caught | missed | caught | 2 |
| text as the argument of a program | caught | missed | caught | 1 |
| two halves in two temporary files | caught | - | caught | 4 |
| write outside the run folder by the C library | caught | - | caught | 1 |
| error that carries the text | clean | clean | clean | 0 |

Missed or false alarms now: 0 of 16.

## What was found and closed (2026-11-24)

The first run caught 1 of 13 faults: the trial read the files of the run folder for plain values and the Python log and output streams, nothing else. Closed in `eval/transit_leaks.py`: any file the request opens for writing is a finding whatever it holds (so a hidden, compressed or deleted copy, and a file outside the run folder, are seen); descriptors 1 and 2 are captured below the Python streams; every log record is read when it is made, wherever it goes; a connection, a name lookup, another program or the loading of a C library during the request is a finding. Two scenarios were added after the fixes: two halves in two files (caught by the write rule) and a write by the C library (missed until the loading of a library was watched).

## What stays open

- A fault inside a library that is already loaded and writes without going through Python (the SQLCipher library writes the two databases this way, by design) is not seen as a write; only the scan of the folder sees its files, and only for plain values.
- A copy that leaves by a channel nobody watches (shared memory between processes, a signal, timing) is not looked for.
- The trial runs the code with a stand-in reader; a fault that only shows with the real OCR model is not reached.
