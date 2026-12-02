# Identity separation: an address in a side column

`eval/identity_column.py`, made-up addresses wrapped at the widths of a side column, rules alone. The expectations are in the module and were written before the first run.

| Set | Width | Wrappings | A street word left | Other words removed | Dates lost |
|---|---|---|---|---|---|
| seen | 18 | 16 | 0 | 0 | 0 |
| seen | 24 | 16 | 0 | 0 | 0 |
| seen | 30 | 16 | 0 | 0 | 0 |
| held | 18 | 20 | 2 | 0 | 0 |
| held | 24 | 20 | 0 | 0 | 0 |
| held | 30 | 20 | 0 | 0 | 0 |

## What was left

- held: Doktor Mustafa Enver Bey Caddesi No: 20 at 18: doktor mustafa

## Sidebar pages read by the application

| Pages | A street word left | A given value left | Held back as uncertain when nothing is given | Name left in a CV the model sees |
|---|---|---|---|---|
| 12 | 0 | 0 | 0 | 0 |

## Limits

- The held set was looked at after its first run (4 of 60 then); a street name that runs over two lines above its kind stays.
- Made-up addresses of the Turkish and English forms the rules know on one line; other forms are not cut on one line either.
- A town or a district alone stays by design.
