# Years of a job parted from its dates by a wide blank

`eval/years_columns.py`, lines made by hand; the expectations and the rules tried are in the module. Right when both the years of the thing and of the whole CV are as labelled.

| Group | Kind | Cases | Wrong |
|---|---|---|---|
| chosen on | one column | 8 | 0 |
| chosen on | two columns | 6 | 0 |
| held out | one column | 6 | 0 |
| held out | two columns | 3 | 0 |
| later | one column | 3 | 1 |
| later | two columns | 1 | 0 |

- later, a title no list holds: wanted (2, 3), said (None, 3.0)
