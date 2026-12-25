# Table 9. Questions that have an answer, scored as in v1.2

| configuration | LongMemEval-S | LoCoMo | BEAM 100K, strict | BEAM 100K, own protocol |
|---|---|---|---|---|
| v1.2 open-weight models, nothing rented | 85.3 | 76.7 | 52.8 | 67.0 |
| v1.2 frontier model answers every question | 87.9 | 78.7 | 53.3 | 67.2 |
| Reference: frontier in every seat (September) | 91.5 | 79.5 | 54.2 | 67.5 |
| **v1.3 open-weight models, nothing rented** | **93.0** | **85.0** | **56.1** | **68.1** |
| v1.3 against v1.2 open-weight, paired | +44/−8, p<0.001 | +44/−15, p<0.001 | +34/−22, p=0.14 | |
| v1.3 against v1.2 with a frontier answer, paired | +35/−11, p<0.001 | +39/−17, p=0.005 | +30/−20, p=0.20 | |
| v1.3 against the all-frontier reference, paired | +21/−14, p=0.31 | +36/−17, p=0.013 | +29/−22, p=0.40 | |

Added in v1.3. `reproduction/one-answer-model-2026-12/verify.py` recomputes every cell from the per-question records.
