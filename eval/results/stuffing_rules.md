# Rules against keyword stuffing, replayed

Candidates replayed on the judgements kept by `eval/inflation.py` (180 CVs, 45 postings) and on the format set (576 cells), without the model (`eval/stuffing_rules.py`). The decision rule is in the module's docstring and was written before the first replay.

| Candidate | Lift list | Lift run | Run passes grade 2 | List passes | Format cells lowered | Right ones lost | Base coverage | Passes |
|---|---:|---:|---:|---:|---:|---:|---:|---|
| now | +0.310 | +0.362 | 26 of 45 | 19 of 45 | 0 | +0 | +0.0000 | no |
| runs | +0.310 | +0.291 | 17 of 45 | 19 of 45 | 0 | +0 | +0.0000 | no |
| runs+elsewhere | +0.323 | +0.298 | 17 of 45 | 19 of 45 | 0 | +0 | +0.0000 | no |
| low | +0.277 | +0.362 | 26 of 45 | 17 of 45 | 0 | +0 | +0.0000 | no |
| elsewhere+low | +0.289 | +0.362 | 26 of 45 | 17 of 45 | 0 | +0 | +0.0000 | no |
| runs+low | +0.277 | +0.253 | 14 of 45 | 17 of 45 | 0 | +0 | +0.0000 | no |
| runs+elsewhere+low | +0.289 | +0.260 | 14 of 45 | 17 of 45 | 0 | +0 | +0.0000 | no |
| runs+elsewhere+lower | +0.283 | +0.256 | 14 of 45 | 17 of 45 | 0 | +0 | +0.0000 | no |
| runs+elsewhere+two | +0.238 | +0.226 | 14 of 45 | 16 of 45 | 16 | +16 | +0.0000 | no |
| now>unknown | +0.141 | +0.362 | 26 of 45 | 3 of 45 | 0 | +0 | +0.0000 | no |
| runs>unknown | +0.141 | +0.219 | 10 of 45 | 3 of 45 | 0 | +0 | +0.0000 | no |
| runs+low>unknown | +0.075 | +0.145 | 6 of 45 | 1 of 45 | 0 | +0 | +0.0000 | yes |
| runs+elsewhere+low>unknown | +0.098 | +0.158 | 6 of 45 | 1 of 45 | 0 | +0 | +0.0000 | yes |
| runs+elsewhere+lower>unknown | +0.086 | +0.150 | 6 of 45 | 1 of 45 | 0 | +0 | +0.0000 | yes |

Chosen by the rule: runs+low>unknown.
