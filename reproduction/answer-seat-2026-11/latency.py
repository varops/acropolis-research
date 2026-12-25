"""Table 8 from the published timing records. No model or network calls.
usage: python3 latency.py ../reports/answer-seat-2026-11/latency
Each report times one configuration on the same questions, one user, concurrency 1 (latency_ms is the whole question).
The two local drafts run in parallel, so a combined configuration takes the slower draft plus the settling call
(settle-timings.jsonl; no call when both drafts refuse). Medians over the questions every configuration answered."""
import glob, json, statistics as st, sys
from pathlib import Path

ROOT = Path(sys.argv[1] if len(sys.argv) > 1 else "../reports/answer-seat-2026-11/latency")
FAM = {"gemma": "core_gemSv12", "inkling": "core_inkAv12", "gemma_loop": "agentic_gemSv12", "control": "agentic_upgv12"}
print(f"{'':14s}{'gemma':>8s}{'inkling':>8s}{'single':>8s}{'g-loop':>8s}{'control':>8s}{'settle':>8s}  questions")
for b in ["longmemeval", "locomo", "beam"]:
    L = {k: {q["question_id"]: q["latency_ms"] / 1000 for q in json.load(open(glob.glob(str(ROOT / b / f"ask_{f}lat_*.json"))[0]))["questions"]}
         for k, f in FAM.items()}
    settle = {r["question_id"]: r["ms"] / 1000 for r in map(json.loads, open(ROOT / b / "settle-timings.jsonl"))}
    qs = sorted(set.intersection(*(set(v) for v in L.values())))
    med = lambda xs: round(st.median(xs))
    row = [med(L["gemma"][q] for q in qs), med(L["inkling"][q] for q in qs),
           med(max(L["gemma"][q], L["inkling"][q]) + settle.get(q, 0) for q in qs),
           med(max(L["gemma_loop"][q], L["inkling"][q]) + settle.get(q, 0) for q in qs),
           med(L["control"][q] for q in qs), med(settle.values())]
    print(f"{b:14s}" + "".join(f"{x:8d}" for x in row) + f"  {len(qs)}")
