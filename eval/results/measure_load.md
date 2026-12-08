# Ranking time while a measure runs and gives way

A ranking of four made-up backend CVs, alone, with an extraction measure running on the same model, and alone again (`eval/measure_load.py`).

```
phase    seconds for each ranking             mean
before     15.8   15.9   15.8                   15.8
loaded     22.4   15.8   15.8                   18.0
after      15.9   16.0   15.9                   15.9
loaded over alone: 1.13 times (18.0 s against 15.9 s)
```
