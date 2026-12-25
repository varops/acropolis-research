"""Check every v1.2 number from the published per-question records. No model or network calls.
usage: python3 verify.py ../reports/answer-seat-2026-11
1. every scored run: one record per question, and the summary's strict score equals its records' mean;
2. every v1.2 paper number (Tables 6 and 7, the contradiction table, every paired test in Section 2) is recomputed
   from the records and compared with paper-numbers.json, the file the paper's numbers were copied from."""
import json, sys
from pathlib import Path
from math import comb

ROOT = Path(sys.argv[1] if len(sys.argv) > 1 else "../reports/answer-seat-2026-11")
REF = {"lme": 91.4, "locomo": 81.8, "beam": 56.2}  # published all-frontier reference (v1.0 Table 3)
NAME = {"lme": "longmemeval", "locomo": "locomo", "beam": "beam"}
N = {"lme": 500, "locomo": 435, "beam": 400}


def load(p):
    return {r["question_id"]: r for r in (json.loads(l) for l in open(p))}


def p2(w, l):
    n = w + l; k = min(w, l)
    return min(1, 2 * sum(comb(n, i) for i in range(k + 1)) / 2 ** n) if n else 1


def rows(b):
    J = lambda s, arm: load(ROOT / f"scored/{s}/{NAME[b]}/judge-{arm}/results.jsonl")
    out = {"frontier": load(ROOT / f"scored/live-rejudge/{NAME[b]}/agentic_upgv12/results.jsonl"),
           "gemma": J("live-settle-single", "gemma"), "inkling": J("live-settle-single", "inkling"),
           "gemma_loop": J("live-settle-gemloop", "gemma"),
           "inkling_retrieves": load(ROOT / f"scored/live-rejudge/{NAME[b]}/core_inkBv12/results.jsonl"),
           "inkling_loop": load(ROOT / f"scored/live-rejudge/{NAME[b]}/agentic_inkAv12/results.jsonl"),
           "referee_only": J("live-settle-single", "referee")}
    for name, base_set, rent in [("combo", "live-settle-single", "live-rent-single"), ("thorough", "live-settle-gemloop", "live-rent-gemloop")]:
        ref, g = J(base_set, "referee"), J(base_set, "gemma")
        base = {q: (g[q] if g[q]["abstained"] else ref[q]) for q in ref}  # Gemma's refusal stands
        out[name] = base
        for arm, suffix in [("referee", "settle"), ("upgrade", "loop")]:
            D = J(rent, arm)  # rented answers, disagreement questions only
            out[f"{name}+{suffix}"] = {q: D.get(q, base[q]) for q in base}
            out[f"{name}+{suffix}"]["__rented"] = len(D)
    return out


def stats(A, b):
    A = {q: r for q, r in A.items() if not q.startswith("__")}
    v = list(A.values()); n = len(v)
    traps = [r for r in v if r["category"] == "abstention"]
    ans = [r for r in v if r["category"] != "abstention"]
    s = {"n": n, "strict": round(100 * sum(bool(r["correct"]) for r in v) / n, 1)}
    s["pct_ref"] = round(100 * s["strict"] / REF[b], 1)
    s["traps"] = f"{sum(bool(r['abstained']) for r in traps)}/{len(traps)}"
    s["declined_real"] = sum(bool(r["abstained"]) for r in ans)
    if b == "beam":
        rub = lambda r: r["rubric_score"] if r.get("rubric_score") is not None else float(bool(r["correct"]))
        s["rubric_answerable"] = round(100 * sum(rub(r) for r in ans) / len(ans), 1)
        cr = [r for r in v if r.get("source_category") == "contradiction_resolution"]
        s["contradiction_rubric"] = round(100 * sum(rub(r) for r in cr) / len(cr), 1)
        s["contradiction_correct"] = f"{sum(bool(r['correct']) for r in cr)}/{len(cr)}"
    return s


def paired(A, B):
    k = [q for q in A if q in B and not q.startswith("__")]
    w = sum(bool(A[q]["correct"]) and not B[q]["correct"] for q in k)
    l = sum(bool(B[q]["correct"]) and not A[q]["correct"] for q in k)
    return {"n": len(k), "w": w, "l": l, "p": round(p2(w, l), 4)}


def table():
    res = {}
    for b in ["lme", "locomo", "beam"]:
        R = rows(b)
        res[b] = {name: stats(A, b) for name, A in R.items()}
        for name, A in R.items():
            if "__rented" in A:
                res[b][name]["rented"] = A["__rented"]
            res[b][name]["vs_frontier"] = paired(A, R["frontier"])
        for x, y in [("combo+settle", "combo"), ("combo+loop", "combo"), ("thorough+settle", "thorough"),
                     ("thorough+loop", "thorough"), ("thorough", "combo"), ("combo", "inkling"), ("thorough", "gemma_loop"),
                     ("inkling", "gemma"), ("inkling_loop", "inkling"), ("inkling_retrieves", "inkling"), ("referee_only", "combo")]:
            res[b][x][f"vs_{y}"] = paired(R[x], R[y])
    return res


def main():
    bad = 0
    runs = sorted(ROOT.glob("scored/*/*/*/results.jsonl"))
    for f in runs:
        recs = [json.loads(l) for l in open(f)]
        s = json.loads(f.with_name("summary.json").read_text())
        ids = {r["question_id"] for r in recs}
        strict = round(100 * sum(bool(r["correct"]) for r in recs) / len(recs), 2)
        ok = len(ids) == len(recs) == s["questions"] and abs(strict - s["strict"]) < 0.01
        bad += not ok
        if not ok:
            print(f"FAIL {f.parent}: {len(recs)} records, {len(ids)} ids, strict {strict} vs summary {s['strict']}")
    print(f"{len(runs) - bad}/{len(runs)} scored runs: records and summary agree")
    got, want = table(), json.loads((ROOT / "paper-numbers.json").read_text())
    diffs = [(b, k) for b in want for k in want[b] if got.get(b, {}).get(k) != want[b][k]]
    for b, k in diffs:
        print(f"FAIL {b} {k}: recomputed {got[b].get(k)} vs published {want[b][k]}")
    n = sum(len(v) for v in want.values())
    print(f"{n - len(diffs)}/{n} paper rows recomputed exactly")
    sys.exit(1 if bad or diffs else 0)


main()
