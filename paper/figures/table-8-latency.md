# Table 8. Answer time

| configuration | LongMemEval-S | LoCoMo | BEAM 100K |
|---|---|---|---|
| Gemma single call | 137 | 247 | 346 |
| Inkling single call | 137 | 266 | 302 |
| own everything, single calls | 150 | 295 | 351 |
| own everything, with Gemma's loop | 159 | 327 | 360 |
| same-week control | 154 | 277 | 315 |

Added in v1.2. Eight questions per benchmark, one user, concurrency 1. Records: `reproduction/reports/answer-seat-2026-11/latency/`; `reproduction/answer-seat-2026-11/latency.py` prints the table.
