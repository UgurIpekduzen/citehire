# A CV in the memory of the API process

Made-up CVs (Faker identity values) taken in by the API in a child process; the parent reads the child's memory after each step and counts the places each kind of value is found (`eval/transit_memory.py`). The numbers are places found, not copies kept on purpose: one string can leave several remains (a freed block, a buffer, a database page cache). No model ran. Made-up data only.

| CV | step | identity values | CV body | uploaded bytes | control |
|---|---|---|---|---|---|
| classic | start | 0 | 0 | 0 | 0 |
| classic | uploaded | 28 | 5 | 2 | 0 |
| classic | collected | 28 | 5 | 2 | 0 |
| classic | erased | 12 | 3 | 2 | 0 |
| labeled | start | 0 | 0 | 0 | 0 |
| labeled | uploaded | 28 | 7 | 2 | 0 |
| labeled | collected | 28 | 7 | 2 | 0 |
| labeled | erased | 13 | 4 | 2 | 0 |
| turkish | start | 0 | 0 | 0 | 0 |
| turkish | uploaded | 33 | 10 | 2 | 0 |
| turkish | collected | 33 | 10 | 2 | 0 |
| turkish | erased | 19 | 8 | 2 | 0 |
| two_phones | start | 0 | 0 | 0 | 0 |
| two_phones | uploaded | 39 | 6 | 2 | 0 |
| two_phones | collected | 39 | 6 | 2 | 0 |
| two_phones | erased | 22 | 5 | 2 | 0 |
| classic (control) | start | 0 | 0 | 0 | 0 |
| classic (control) | uploaded | 28 | 5 | 2 | 1 |
| classic (control) | collected | 28 | 5 | 2 | 1 |
| classic (control) | erased | 12 | 3 | 2 | 1 |

## Reading it

- `start` is the baseline of a process that has taken in nothing; it must be 0 (a value found there would be the trial's own).
- `control` is a canary kept on purpose; found at every step after it is made, so the reading works.
- Result of 2026-11-24: nothing at `start`; after the upload the identity values were found in 28 to 39 places, the CV body in 5 to 10 and the uploaded bytes in 2; a collection changed nothing (the remains are not garbage the collector can free: buffers, the database's page cache and freed blocks that were not wiped); the erasure took the identity values to 12 to 22 places and the CV body to 3 to 8, and the uploaded bytes stayed at 2.
- A count above 0 after `erased` means the memory still holds a value of a person who was erased. Python does not wipe freed memory, so this is expected; it is read only by a program with the owner's rights, which can read the files and the key as well.

## What this does not cover

- The swap file, a core dump and the memory of the OCR server.
- A measurement of how long a remain stays: only the four steps are looked at.
