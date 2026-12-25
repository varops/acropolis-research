# One model in the answer seat (v1.3)

The scripts behind the paper's v1.3 rows (Section 2, "One model in the answer seat"; Tables 9 to 11; Appendix A.11).

| file | what it does |
|---|---|
| `verify.py` | checks each scored run against its summary and recomputes every v1.3 score and paired test from the records; no model calls |
| `paper_replay.py` | the judge: v1.2's, plus the two rules that read refusals from the answer's fields. `--no-premise-rule --no-corrected-person-rule` scores the reply text alone, as v1.2 did |
| `own-server-rule.md` | what would count as a match on our own server, written before it answered |
| `package_v13.py` | copies the records here with dataset text withheld |

Records, in `../reports/one-answer-model-2026-12/`:

| set | rows |
|---|---|
| `scored/answer-fields` | the full run, refusals read from the answer's fields |
| `scored/reply-text` | the same answers, scored as in v1.2 |
| `scored/contradictions-pass-2`, `-3` | two more passes over BEAM's 40 contradiction questions |
| `model-swap/` | 20 December: v1.2's combination and Glimmer alone, on the same record |
| `own-server/hosted-again`, `own-server/own-server` | the 300 questions, asked again at the host and on our server |
| `own-server/rebuilt-hosted`, `own-server/rebuilt-own-server` | five conversations rebuilt and answered, hosted and on our server |
| `paper-numbers.json` | every number, as `verify.py` computes it |
