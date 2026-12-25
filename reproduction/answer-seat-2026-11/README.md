# The answer seat, revisited (v1.2)

This directory holds the scripts behind the paper's v1.2 rows (Section 2, "The answer seat, revisited"; Tables 5 to 8; Appendix A.11). Version 1.2 changes the answer seat from Gemma-4-31B to Inkling 2 Mini, with Gemma's single call or loop as a second draft. The understanding and retrieval seats stay Gemma's.

Records: `../reports/answer-seat-2026-11/`. Dataset-derived text (each question's `gold` answer and each observation's `excerpt`) is withheld as SHA-256 and length, as everywhere in this bundle. Everything else is as written.

## Check the published numbers

```bash
python3 verify.py ../reports/answer-seat-2026-11
python3 latency.py ../reports/answer-seat-2026-11/latency
```

No model or network calls. `verify.py`:

- confirms each of the 97 scored runs has one record per question and a summary that matches its records;
- recomputes every v1.2 number in Section 2 (Tables 6 and 7, the contradiction table and every paired test) from the records;
- compares them with `paper-numbers.json`, the file the paper's numbers were copied from.

All 97 runs and all 39 rows pass. `latency.py` prints Table 8. Table 5's cells are the `strict` and `traps_refused` fields of the `replay-answer-seat` summaries.

## What the records are

| path | what it holds |
|---|---|
| `live-reports/<benchmark>/lon1, lon2/` | the campaign's ask reports, one per shard or part, as the harness wrote them |
| `scored/<set>/<benchmark>/<arm>/` | `results.jsonl` (one record per question) and `summary.json`, each judged by `paper_replay.py --stored` |
| `latency/<benchmark>/` | the timing runs (8 questions, concurrency 1) and the settling calls' times |
| `paper-numbers.json` | every v1.2 number, as `v12_paper_table.py` printed it |

Live report families:

| family | seats |
|---|---|
| `core_gemSv12` | Gemma single call |
| `core_inkAv12` | Inkling single call over Gemma's retrieval |
| `agentic_gemL` | Gemma's loop (22 November, the September binary) |
| `agentic_inkAv12` | Inkling in the loop |
| `core_inkBv12` | Inkling retrieves (rewrite and rerank) and answers |
| `agentic_upgv12` | same-week control: Gemma retrieves, the `gemini-3.7-flash` loop answers |

Scored sets. The `replay-` sets replay the September runs' stored evidence (23 November); the `live-` sets judge or settle the campaign's own drafts.

| set | rows |
|---|---|
| `replay-answer-seat` | Table 5: the answer seat alone (stored, Gemma, Inkling, `gemini-3.7-flash`, Inkling 2 Small) |
| `replay-clause` | the attribution clause, Inkling with and without it |
| `replay-settle`, `replay-settle-gemma`, `replay-settle-gemloop`, `replay-rent` | settling variants on the September drafts: Inkling settles, Gemma settles, Gemma's loop as the draft, rented settling |
| `live-rejudge` | the control, Inkling in the loop, Inkling retrieves: live answers re-judged |
| `live-settle-single` | single-call drafts: `judge-gemma`, `judge-inkling`, `judge-referee` (Inkling settles), `judge-veto` (Gemma's refusal stands, else Inkling) |
| `live-settle-gemloop` | the same, with Gemma's loop as Gemma's draft |
| `live-rent-single`, `live-rent-gemloop` | questions sent out on disagreement: `judge-referee` (one `gemini-3.7-flash` settling call), `judge-upgrade` (the control's loop answer) |

A configuration in Tables 6 and 7 is composed per question from these. Its answer is the settled answer, unless Gemma's draft refused, in which case the refusal stands. A rental row replaces that answer on the rented questions only. `verify.py` and `v12_paper_table.py` hold the rule.

## Scripts

- `paper_replay.py`: the paper's judge and answer protocol, ported from the Rust harness (`assembly_v2`, the A.10 judge prompts, the BEAM rubric and event-ordering scoring). `--stored` judges answers already in a report.
- `referee.py`: the settling pass. It reads the two families' reports and evidence envelopes and writes stand-in reports for `paper_replay.py --stored`. `--subset disagree --referee gemini` writes the rented arm.
- `upgrade_report.py`: the loop-rental arm, the control's answers on the rented questions.
- `v12_paper_table.py`: every v1.2 number, from the bundle's working layout; `verify.py` is the same computation over the published layout.
- `package_v12.py`: how the records here were produced from the working bundle (withholding included).
- `serving/`: the vLLM start scripts for both models on one H200 (`ink-serve.sh 0.36 131072 medium`, `start-gemma-paper.sh 0.55`).

Our prompts are not redistributed here. That covers `acropolis_contract.py` (the `assembly_v2` answer contract, SHA-256 `1a60174dd600a08b00a27e1496f217d1b7bc8564c502cba23aaa1c5576c142eb`) and `pythia_prompt.py` (the loop's system prompt, SHA-256 `a62f64307227d16fe203d913917686606391bba98ded0402ddec41dfe60c1b90`). Both are verbatim copies from the harness at tag `whitepaper-2026-11`. Judging stored answers needs neither; answering or settling anew needs both beside the scripts. The settling pass's review rule is in `referee.py`.

## Re-run it

The live rows need the harness (`varys` tag `whitepaper-2026-11`), the September local brains, and both models served as in `serving/`. The ask commands are A.10's, with `--answer-model inkling-2-mini` and `VARYS_SAMPLING_DEFAULT_MODELS=inkling-2-mini`. Judging and settling run on stored reports:

```bash
export OPENROUTER_API_KEY=...
python3 -I referee.py --bench beam --out runs/referee-v12 --inkling-family core_inkAv12 --gemma-family core_gemSv12
python3 -I paper_replay.py --bench beam --stored --reports runs/referee-v12/beam/report_referee.json \
  --data beam_100K.json --arm referee --out runs/referee-v12/beam/judge-referee
```

`referee.py` reads the live reports from `runs/live/<lme|loco|beam>/lon1, lon2/` under the working directory and rebuilds each question's evidence envelope from them. Running needs the unredacted reports, because the evidence excerpts in this bundle are hashes. Every model call is cached in the run directory, so an interrupted run resumes without repeating calls.
