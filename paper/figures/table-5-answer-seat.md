# Table 5. Answer seat only, same stored evidence, our protocol

| | Gemma-4-31B | Inkling 2 Mini | frontier answer |
|---|---|---|---|
| LongMemEval-S | 84.6 | 89.4 | 87.2 |
| LoCoMo | 74.0 | 73.8 | 75.9 |
| BEAM 100K, strict | 42.0 | 51.3 | 52.3 |
| BEAM 100K contradiction resolution, rubric | 29.5 | 80.0 | 77.6 |
| unanswerable traps refused, LongMemEval / LoCoMo / BEAM | 26 / 70 / 23 | 26 / 41 / 17 | 28 / 70 / 31 |

Added in v1.2. Stored evidence of the September fully local runs, only the answer model changes; judged by `paper_replay.py --stored`. Per-question records: `reproduction/reports/answer-seat-2026-11/scored/replay-answer-seat/`.
