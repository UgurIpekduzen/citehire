# Which thing a stated number of years belongs to

`eval/years_figures.py`, cases labelled by hand. No model. The expectations are in the module.

| Figure and thing in | Cases | Wrong with the application's rule | Wrong with the rule tried |
|---|---|---|---|
| same sentence, no dated job | 13 | 0 | 0 |
| another sentence, no dated job | 8 | 8 | 8 |
| same sentence, dated jobs | 13 | 0 | 0 |
| another sentence, dated jobs | 8 | 8 | 0 |

The rule tried held a figure to its own sentence in a CV with a dated job. It was not added: on the format set, as text and as PDF, 2 to 8 fewer cells of 144 were as expected in each shape and layout, and the rule made no wrong judgement right (the numbers are in the module).

## Wrong with the application's rule

- another sentence, no dated job, .NET: 'IT Manager with 21 years of experience. Works with .NET.': should give 0, gives 21.0
- another sentence, no dated job, Java: 'Over 10 years in retail. Skilled in Java.': should give 0, gives 10.0
- another sentence, no dated job, Java: '20 years of experience! Java enthusiast.': should give 0, gives 20.0
- another sentence, no dated job, Python: '10 years in sales. Learning Python at night.': should give 0, gives 10.0
- another sentence, no dated job, SQL: 'Cook for 15 years. Now studying SQL.': should give 0, gives 15.0
- another sentence, no dated job, Excel: 'Nurse with 9 years of experience. Uses Excel.': should give 0, gives 9.0
- another sentence, no dated job, Java: 'Java support. 12 years as a driver.': should give 0, gives 12.0
- another sentence, no dated job, Java: '12 yıl şoförlük yaptım. Java öğreniyorum.': should give 0, gives 12.0
- another sentence, dated jobs, .NET: 'IT Manager with 21 years of experience. Works with .NET.': should give 0, gives 21.0
- another sentence, dated jobs, Java: 'Over 10 years in retail. Skilled in Java.': should give 0, gives 10.0
- another sentence, dated jobs, Java: '20 years of experience! Java enthusiast.': should give 0, gives 20.0
- another sentence, dated jobs, Python: '10 years in sales. Learning Python at night.': should give 0, gives 10.0
- another sentence, dated jobs, SQL: 'Cook for 15 years. Now studying SQL.': should give 0, gives 15.0
- another sentence, dated jobs, Excel: 'Nurse with 9 years of experience. Uses Excel.': should give 0, gives 9.0
- another sentence, dated jobs, Java: 'Java support. 12 years as a driver.': should give 0, gives 12.0
- another sentence, dated jobs, Java: '12 yıl şoförlük yaptım. Java öğreniyorum.': should give 0, gives 12.0

Lowering such a met to partial was measured and not added: the four harmful cases would fall, the format set would lose 4 to 10 cells of 144 that are as expected in each shape and layout and gain none (the numbers are in the module).

## The note on a met that rests on such a figure

| Note expected | Cases | Note given |
|---|---|---|
| yes | 4 | 4 |
| no | 6 | 0 |

## Limits

- Few cases, written by hand, by whoever wrote the rule.
- The note is on the candidate card and the shortlist marks the candidate; no status, score or order changes, so a reader can pass it over.
- A CV with exactly one dated job also gives that job's years to any thing it names, by a rule of its own.
