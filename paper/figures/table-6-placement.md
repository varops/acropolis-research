# Table 6. Placement, v1.1 and v1.2, against the same all-frontier reference

| configuration | LongMemEval-S | LoCoMo | BEAM 100K, strict | BEAM 100K, own protocol | questions sent out |
|---|---|---|---|---|---|
| v1.1 own everything, best local configuration per benchmark | 87.4 (95.6) | 76.3 (93.3) | 47.2 (84.0) | 57.3 (84.9) | none |
| v1.2 own everything, single calls | 85.4 (93.4) | 74.3 (90.8) | 53.5 (95.2) | 64.3 (95.3) | none |
| v1.2 own everything, with Gemma's loop | 86.0 (94.1) | 78.9 (96.5) | 53.8 (95.7) | 64.9 (96.1) | none |
| v1.2 rent when the local models disagree | 87.2 (95.4) | 77.0 (94.1) | 54.8 (97.5) | 65.7 (97.3) | 5.8, 19.8 and 5.3 percent |
| v1.2 own the knowledge, rent the thinking (same-week control) | 87.8 (96.1) | 78.4 (95.8) | 54.8 (97.5) | 65.5 (97.0) | every question |
| v1.1 own the knowledge, rent the thinking | 90.0 (98.5) | 79.3 (96.9) | 53.8 (95.7) | 66.4 (98.4) | every question |
| Reference: published brains, frontier in every seat | 91.4 | 81.8 | 56.2 | 67.5 | every question |

Added in v1.2. v1.2 rows: live campaign, 22 to 26 November 2026, one judge (`paper_replay.py --stored`). v1.1 rows and the reference as published. Per-question records: `reproduction/reports/answer-seat-2026-11/scored/` and `reproduction/reports/answer-seat-2026-11/live-reports/`; `reproduction/answer-seat-2026-11/verify.py` recomputes every v1.2 cell.
