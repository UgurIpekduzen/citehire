# Phone numbers: our rules and the `phonenumbers` library

`eval/phone_trial.py`. Library 9.0.44, licence: Apache-2.0, dependencies: none. Every number is made up; connections were refused while it ran.

## Numbers to cut (30 spellings in 4 places, 120 texts)

| Candidate | Whole | In part | Left | ms a text |
|---|---|---|---|---|
| A rules | 108 | 0 | 12 | 0.02 |
| B library | 104 | 0 | 16 | 0.28 |
| C both | 108 | 0 | 12 | 0.05 |

By country (texts cut whole):

| Candidate | TR | DE | GB | US | DK | HK |
|---|---|---|---|---|---|---|
| A rules | 56/60 | 16/16 | 12/12 | 16/16 | 4/8 | 4/8 |
| B library | 56/60 | 16/16 | 12/12 | 12/16 | 4/8 | 4/8 |
| C both | 56/60 | 16/16 | 12/12 | 16/16 | 4/8 | 4/8 |

Spellings not cut whole everywhere:

- A rules: `0532_201_45_67` x4; `32 12 34 56` x4; `2345 6789` x4
- B library: `0532_201_45_67` x4; `1-212-555-0148` x4; `32 12 34 56` x4; `2345 6789` x4
- C both: `0532_201_45_67` x4; `32 12 34 56` x4; `2345 6789` x4

## Texts with no phone (280)

| Candidate | Stretches cut | Dates touched | Examples |
|---|---|---|---|
| A rules | 6 | 0 | `4500123987`, `123 456 78 90`, `6457 8413 26`, `978-3-16-148410-0`, `2015510042`, `15 000 - 20 000` |
| B library | 20 | 12 | `03/2013 - 09.2014`, `01.2019 - 03.2023`, `11.2013 - 2014`, `2013-04.2015`, `2.14.1990`, `1 200 000`, `1750000`, `4500123987` |
| C both | 26 | 12 | `03/2013 - 09.2014`, `01.2019 - 03.2023`, `11.2013 - 2014`, `2013-04.2015`, `2.14.1990`, `1 200 000`, `1750000`, `4500123987` |

## The rule decided before the run

C cuts 108 whole against 108 for A and touches 12 dates against 0: it is not taken.

## Limits

- The first run (2026-11-27) found the rules losing dates and numbers too; they were changed with this list in view, so the A row is no longer a count on unseen cases (the first run is in the history).
- The numbers and lines are written by the author of the rules.
- Region hint TR: another hint changes what the library finds in a number with no code.
- A cut is judged on the digits; one run on one machine.
