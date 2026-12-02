# Ranges one under another

`eval/years_stacked.py`, lines made by hand; the expectations and the rules are in the module. Wrong when the years of the whole CV are not as labelled. Held out is shown for every rule, but only the chosen rule's is read.

| Rule | Group | Kind | Cases | Wrong |
|---|---|---|---|---|
| before | chosen on | one range under another | 6 | 5 |
| before | chosen on | an open end not listed | 1 | 1 |
| before | chosen on | a line under an open end opens with a year | 1 | 1 |
| before | chosen on | a month cut from its year | 2 | 0 |
| before | chosen on | a month not listed cut from its year | 1 | 0 |
| before | chosen on | ranges with no word at the end | 1 | 0 |
| before | held out | one range under another | 3 | 2 |
| before | held out | an open end not listed | 1 | 1 |
| before | held out | a line under an open end opens with a year | 1 | 1 |
| before | held out | a month cut from its year | 1 | 0 |
| before | held out | a month not listed cut from its year | 1 | 0 |
| no_open_end | chosen on | one range under another | 6 | 0 |
| no_open_end | chosen on | an open end not listed | 1 | 1 |
| no_open_end | chosen on | a line under an open end opens with a year | 1 | 0 |
| no_open_end | chosen on | a month cut from its year | 2 | 0 |
| no_open_end | chosen on | a month not listed cut from its year | 1 | 0 |
| no_open_end | chosen on | ranges with no word at the end | 1 | 0 |
| no_open_end | held out | one range under another | 3 | 0 |
| no_open_end | held out | an open end not listed | 1 | 1 |
| no_open_end | held out | a line under an open end opens with a year | 1 | 0 |
| no_open_end | held out | a month cut from its year | 1 | 0 |
| no_open_end | held out | a month not listed cut from its year | 1 | 0 |
| same_line | chosen on | one range under another | 6 | 0 |
| same_line | chosen on | an open end not listed | 1 | 0 |
| same_line | chosen on | a line under an open end opens with a year | 1 | 0 |
| same_line | chosen on | a month cut from its year | 2 | 0 |
| same_line | chosen on | a month not listed cut from its year | 1 | 1 |
| same_line | chosen on | ranges with no word at the end | 1 | 0 |
| same_line | held out | one range under another | 3 | 0 |
| same_line | held out | an open end not listed | 1 | 0 |
| same_line | held out | a line under an open end opens with a year | 1 | 0 |
| same_line | held out | a month cut from its year | 1 | 0 |
| same_line | held out | a month not listed cut from its year | 1 | 1 |
| both | chosen on | one range under another | 6 | 0 |
| both | chosen on | an open end not listed | 1 | 0 |
| both | chosen on | a line under an open end opens with a year | 1 | 0 |
| both | chosen on | a month cut from its year | 2 | 0 |
| both | chosen on | a month not listed cut from its year | 1 | 1 |
| both | chosen on | ranges with no word at the end | 1 | 0 |
| both | held out | one range under another | 3 | 0 |
| both | held out | an open end not listed | 1 | 0 |
| both | held out | a line under an open end opens with a year | 1 | 0 |
| both | held out | a month cut from its year | 1 | 0 |
| both | held out | a month not listed cut from its year | 1 | 1 |
| application | chosen on | one range under another | 6 | 0 |
| application | chosen on | an open end not listed | 1 | 0 |
| application | chosen on | a line under an open end opens with a year | 1 | 0 |
| application | chosen on | a month cut from its year | 2 | 0 |
| application | chosen on | a month not listed cut from its year | 1 | 1 |
| application | chosen on | ranges with no word at the end | 1 | 0 |
| application | held out | one range under another | 3 | 0 |
| application | held out | an open end not listed | 1 | 0 |
| application | held out | a line under an open end opens with a year | 1 | 0 |
| application | held out | a month cut from its year | 1 | 0 |
| application | held out | a month not listed cut from its year | 1 | 1 |

- before, chosen on, 2024 - present over 2021 - 2023: wanted 4, said None
- before, chosen on, 2024 - present over 2021 - 2023: wanted 4, said None
- before, chosen on, 2020 - halen over 2016 - 2019: wanted 9, said None
- before, chosen on, 2022 - günümüz over 2018 - 2021: wanted 7, said None
- before, chosen on, 2023 - present over 2025 - current: wanted 3, said 2.0
- before, chosen on, ongoing over a closed range: wanted 3, said None
- before, chosen on, an award under an open end: wanted 2, said None
- before, held out, 2023 - now over 2020 - 2022: wanted 5, said None
- before, held out, 2020 - current over 2015 - 2018: wanted 9, said None
- before, held out, heute over a closed range: wanted 3, said None
- before, held out, a prize under today: wanted 1, said None
- no_open_end, chosen on, ongoing over a closed range: wanted 3, said None
- no_open_end, held out, heute over a closed range: wanted 3, said None
- same_line, chosen on, marzec cut: wanted 2, said None
- same_line, held out, augusti cut: wanted 3, said None
- both, chosen on, marzec cut: wanted 2, said None
- both, held out, augusti cut: wanted 3, said None
- application, chosen on, marzec cut: wanted 2, said None
- application, held out, augusti cut: wanted 3, said None
