# Ranking time while an extraction measure runs

A ranking of four made-up backend CVs, alone, with an extraction measure running on the same model, and alone again (`eval/measure_load.py`).

```
phase    seconds for each ranking             mean
before     15.2   14.5   15.0                   14.9
loaded    225.1  153.3  152.9                  177.1
after      14.9   14.9   15.0                   14.9
loaded over alone: 11.87 times (177.1 s against 14.9 s)
```
