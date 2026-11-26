"""Every v1.2 paper number from the live campaign (2026-11-24/26), one judge (paper_replay --stored, paper protocol).
usage: v12_paper_table.py [--json OUT]
Rows are per-question unions of judged results; combos = referee answer unless Gemma's draft refused (Gemma's refusal
stands); rentals replace the combo's answer on the disagreement questions only."""
import json, sys
from math import comb
from pathlib import Path

REF = {"lme": 91.4, "locomo": 81.8, "beam": 56.2}  # published all-frontier reference (v1.0 Table 3)
BENCHES = ["lme", "locomo", "beam"]


def load(p):
    return {r["question_id"]: r for r in (json.loads(l) for l in open(p))}


def p2(w, l):
    n = w + l; k = min(w, l)
    return min(1, 2 * sum(comb(n, i) for i in range(k + 1)) / 2 ** n) if n else 1


def rows(b):
    J = lambda d, arm: load(f"runs/{d}/{b}/judge-{arm}/results.jsonl")
    R = lambda fam: load(f"runs/rejudge-v12/{b}/{fam}/results.jsonl")
    out = {}
    out["frontier"] = R("agentic_upgv12")
    out["gemma"] = J("referee-v12", "gemma")
    out["inkling"] = J("referee-v12", "inkling")
    out["gemma_loop"] = J("referee-v12-gemL", "gemma")
    out["inkling_retrieves"] = R("core_inkBv12")
    out["inkling_loop"] = R("agentic_inkAv12")
    out["referee_only"] = J("referee-v12", "referee")
    for name, base_dir, rent in [("combo", "referee-v12", "single"), ("thorough", "referee-v12-gemL", "gemL")]:
        ref, g = J(base_dir, "referee"), J(base_dir, "gemma")
        base = {q: (g[q] if g[q]["abstained"] else ref[q]) for q in ref}
        out[name] = base
        for arm, suffix in [("referee", "settle"), ("upgrade", "loop")]:
            D = load(f"runs/referee-rent-v12/{rent}/{b}/judge-{arm}/results.jsonl")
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


def main():
    res = {}
    for b in BENCHES:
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
    if "--json" in sys.argv:
        Path(sys.argv[sys.argv.index("--json") + 1]).write_text(json.dumps(res, indent=1))
    for b in BENCHES:
        print(f"== {b}")
        for name, s in res[b].items():
            extra = {k: v for k, v in s.items() if k.startswith("vs_") or k in ("rented", "contradiction_rubric", "contradiction_correct", "rubric_answerable")}
            print(f"  {name:18s} {s['strict']:5.1f} ({s['pct_ref']:5.1f}%) traps {s['traps']:6s} declined {s['declined_real']:3d}  "
                  + "  ".join(f"{k}={v['w']}/-{v['l']} p={v['p']}" if isinstance(v, dict) else f"{k}={v}" for k, v in extra.items()))


main()
