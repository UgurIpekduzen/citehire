# Years of a job parted from its dates by a wide blank

`eval/years_columns.py`, lines made by hand; the expectations and the rules tried are in the module. Right when both the years of the thing and of the whole CV are as labelled.

| Group | Kind | Cases | Wrong |
|---|---|---|---|
| chosen on | one column | 8 | 0 |
| chosen on | two columns | 6 | 2 |
| held out | one column | 6 | 0 |
| held out | two columns | 3 | 1 |

- chosen on, a skill list beside dates: wanted (None, 3), said (2.0, 3.0)

- chosen on, a contact column beside dates: wanted (None, 4), said (3.0, 4.0)

- held out, hobbies beside dates: wanted (None, 4), said (3.0, 4.0)
