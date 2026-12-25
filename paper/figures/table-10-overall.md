# Table 10. All questions, under both rules

| | LongMemEval-S (500) | LoCoMo (435, as in v1.2) | LoCoMo (all 1,986) | BEAM 100K (400) |
|---|---|---|---|---|
| v1.2 open-weight, overall | 86.0 | 78.9 | | 53.8 |
| Reference: all-frontier, overall | 91.4 | 81.8 | | 56.2 |
| **v1.3 overall, refusals read from the field** | **92.4** | **85.7** | **85.5** | **56.0** |
| of which: real questions | 92.6 | 84.1 | 85.6 | 55.3 |
| of which: traps correct | 27 of 30 | 81 of 88 | 381 of 446 | 25 of 40 |
| real questions declined | 15 of 470 | 16 of 347 | 70 of 1,540 | 4 of 360 |
| v1.3 overall, reply text only, as in v1.2 | 88.8 | 69.2 | 68.1 | 55.0 |
| of which: traps correct | 7 of 30 | 6 of 88 | 23 of 446 | 18 of 40 |

Added in v1.3. `reproduction/one-answer-model-2026-12/verify.py` recomputes every cell from the per-question records.
