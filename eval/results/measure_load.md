# Ranking time while a measure runs and gives way

A ranking of four made-up backend CVs, alone, with an extraction measure running on the same model, and alone again (`eval/measure_load.py`).

```
phase    seconds for each ranking             mean
before     14.9   14.9   14.9                   14.9
loaded     18.3   15.0   15.0                   16.1
after      15.0   15.0   15.0                   15.0
loaded over alone: 1.08 times (16.1 s against 15.0 s)
```
