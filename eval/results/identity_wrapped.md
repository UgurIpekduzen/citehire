# Identity separation: values broken over lines

`eval/identity_wrapped.py`, 259 made-up CVs wrapped at each width, rules alone. The expectations are in the module and were written before the first run.

| Width | Addresses | Part back, line by line | Part back, across lines | E-mails | Part back, line by line | Part back, across lines | Other words removed | Dates lost |
|---|---|---|---|---|---|---|---|---|
| 18 | 201 | 201 | 19 | 259 | 8 | 8 | 0 | 0 |
| 24 | 201 | 198 | 9 | 259 | 5 | 5 | 0 | 0 |
| 30 | 201 | 184 | 3 | 259 | 3 | 3 | 1 | 0 |
| 40 | 201 | 115 | 5 | 259 | 3 | 3 | 0 | 0 |
| 60 | 201 | 8 | 1 | 259 | 1 | 1 | 0 | 0 |

## Limits

- Wrapping at a width keeps words whole; an e-mail address, one word, is therefore not broken here (the tests break it).
- Only values the rules remove from the CV as written are judged.
- The tagger is not run.
