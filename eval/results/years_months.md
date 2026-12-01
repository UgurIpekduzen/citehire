# The word before a year

`eval/years_months.py`, lines made by hand; the expectations and the rules tried are in the module. Right when both the years of the thing and of the whole CV are as labelled.

| Group | Kind | Cases | Wrong |
|---|---|---|---|
| chosen on | a word that is no month | 4 | 0 |
| chosen on | English or Turkish month | 5 | 0 |
| chosen on | month of a listed language | 3 | 0 |
| chosen on | month of another language | 2 | 1 |
| chosen on | title above its date line | 2 | 0 |
| held out | a word that is no month | 4 | 0 |
| held out | English or Turkish month | 2 | 0 |
| held out | month of a listed language | 2 | 0 |
| held out | month of another language | 1 | 1 |
| held out | title above its date line | 1 | 0 |

- chosen on, styczeń to marzec: wanted (2, 3), said (None, 3.0)

- held out, kwiecień to lipiec: wanted (2, 3), said (None, 3.0)
