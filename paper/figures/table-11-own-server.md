# Table 11. The same 300 questions, hosted and on our own server

| | hosted, published run | hosted, asked again | our own server |
|---|---|---|---|
| all 300 | 74.3 | 75.3 | 76.3 |
| LongMemEval-S (100) | 87.0 | 84.0 | 86.0 |
| LoCoMo (100) | 82.0 | 87.0 | 84.0 |
| BEAM 100K (100) | 54.0 | 55.0 | 59.0 |
| grade differs from the published run | | 6.3% | 6.0% |
| paired against the published run | | +11/−8, p=0.65 | +12/−6, p=0.24 |

Added in v1.3. `reproduction/one-answer-model-2026-12/verify.py` recomputes every cell from the per-question records.
