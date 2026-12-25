"""Recompute every v1.3 number from the published per-question records. No model or network calls.
usage: python3 -I verify.py [--write]     (--write saves paper-numbers.json; without it the file is checked)"""
import glob, json, sys
from math import comb
from pathlib import Path

REP = Path(__file__).resolve().parent.parent / "reports"
V13, V12 = REP / "one-answer-model-2026-12", REP / "answer-seat-2026-11/scored"
NAME = {"lme": "longmemeval", "locomo": "locomo", "beam": "beam"}
# the all-frontier reference (Section 2): reports, file prefix, published score
REF = {"lme": ("longmemeval/reference-published-brains-2026-09", "ask_agentic_g37p2_", 91.4),
       "locomo": ("locomo/local-campaign-2026-09", "ask_core_frontier_", 81.8),
       "beam": ("beam/100k-published-brains-2026-09", "ask_agentic_frontier_", 56.2)}


def load(p):
    return {r["question_id"]: r for r in map(json.loads, open(p))}


def reference(b):
    d, prefix, want = REF[b]; out = {}
    for f in glob.glob(f"{REP / d}/**/{prefix}*.json", recursive=True):
        for q in json.load(open(f))["questions"]:
            out[q["question_id"]] = q
    got = round(100 * sum(bool(q["correct"]) for q in out.values()) / len(out), 1)
    assert got == want, (b, len(out), got, want)
    return out


def v12(b):
    J = lambda arm: load(V12 / f"live-settle-gemloop/{NAME[b]}/judge-{arm}/results.jsonl")
    ref, g = J("referee"), J("gemma")
    return {q: (g[q] if g[q]["abstained"] else ref[q]) for q in ref}, load(V12 / f"live-rejudge/{NAME[b]}/agentic_upgv12/results.jsonl")


def p2(w, l):
    n, k = w + l, min(w, l)
    return min(1, 2 * sum(comb(n, i) for i in range(k + 1)) / 2 ** n) if n else 1


trap = lambda r: r["category"] == "abstention"
rub = lambda r: r["rubric_score"] if r.get("rubric_score") is not None else float(bool(r["correct"]))
pct = lambda xs: round(100 * sum(xs) / len(xs), 1)


def row(A, K):
    real, tr = [A[q] for q in K if not trap(A[q])], [A[q] for q in K if trap(A[q])]
    s = {"n": len(K), "overall": pct([bool(A[q]["correct"]) for q in K]), "real": pct([bool(r["correct"]) for r in real]),
         "real_n": len(real), "traps": f"{sum(bool(r['correct']) for r in tr)}/{len(tr)}", "traps_refused": f"{sum(bool(r.get('abstained')) for r in tr)}/{len(tr)}",
         "real_declined": sum(bool(r.get("abstained")) for r in real)}
    if any(r["source_category"] == "contradiction_resolution" for r in real):
        cr = [r for r in real if r["source_category"] == "contradiction_resolution"]
        have = [r["rubric_score"] for r in real if r.get("rubric_score") is not None]  # the reference's published basis
        s |= {"own_protocol": pct(have), "own_protocol_declined_as_0": pct([rub(r) for r in real]), "contradiction_rubric": pct([rub(r) for r in cr]),
              "contradiction_correct": f"{sum(bool(r['correct']) for r in cr)}/{len(cr)}"}
    return s


def paired(A, B, K):
    w = sum(bool(A[q]["correct"]) and not B[q]["correct"] for q in K)
    l = sum(bool(B[q]["correct"]) and not A[q]["correct"] for q in K)
    return {"n": len(K), "gained": w, "lost": l, "differ": round(100 * (w + l) / len(K), 1), "p": float(f"{p2(w, l):.2g}")}


def numbers():
    out = {}
    for b, n in NAME.items():
        S = lambda s: load(V13 / s / n / "results.jsonl")
        fields, text = S("scored/answer-fields"), S("scored/reply-text")
        local, rented = v12(b); old = {"v12_open": local, "v12_rented": rented, "all_frontier": reference(b)}
        K = sorted(local); real = [q for q in K if not trap(fields[q])]
        o = out[b] = {"answer_fields": row(fields, K), "reply_text": row(text, K)}
        if len(fields) > len(K):
            o["answer_fields_all"], o["reply_text_all"] = row(fields, sorted(fields)), row(text, sorted(text))
        for k, A in old.items():
            if set(A) != set(K):
                print("note", b, k, "has", len(set(A) & set(K)), "of", len(K), "questions")
            o[k] = row(A, sorted(set(A) & set(K)))
            o[f"real_vs_{k}"] = paired(text, A, [q for q in real if q in A])
            o[f"real_vs_{k}_answer_fields"] = paired(fields, A, [q for q in real if q in A])
            o[f"share_of_real_{k}"] = round(100 * o["reply_text"]["real"] / o[k]["real"], 1)
        two, one = S("model-swap/v12-combination"), S("model-swap/one-model"); M = sorted(two)
        o["model_swap"] = {"v12_combination": row(two, M), "one_model": row(one, M), "paired": paired(one, two, M)}
        if b == "beam":
            o["contradiction_passes"] = [row(A, sorted(A)) for A in (S("scored/contradictions-pass-2"), S("scored/contradictions-pass-3"))]
    H = {}
    for arm in ("hosted-again", "own-server", "rebuilt-hosted", "rebuilt-own-server"):
        for b, n in NAME.items():
            for q, r in load(V13 / "own-server" / arm / n / "results.jsonl").items():
                H.setdefault(arm, {})[f"{b}|{q}"] = r
    pub = {f"{b}|{q}": r for b, n in NAME.items() for q, r in load(V13 / "scored/answer-fields" / n / "results.jsonl").items()}
    K, X = sorted(H["own-server"]), sorted(H["rebuilt-own-server"])
    acc = lambda A, K: pct([bool(A[q]["correct"]) for q in K])
    c = out["own_server"] = {"questions": len(K), "published": acc(pub, K), "hosted_again": acc(H["hosted-again"], K), "own_server": acc(H["own-server"], K),
        "own_vs_published": paired(H["own-server"], pub, K), "hosted_again_vs_published": paired(H["hosted-again"], pub, K),
        "own_vs_hosted_again": paired(H["own-server"], H["hosted-again"], K)}
    for b in NAME:
        k = [q for q in K if q.startswith(b)]; c[b] = [acc(A, k) for A in (pub, H["hosted-again"], H["own-server"])]
    cnt = lambda A: f"{sum(bool(A[q]['correct']) for q in X)}/{len(X)}"
    c["rebuilt"] = {"published": cnt(pub), "hosted": cnt(H["rebuilt-hosted"]), "own_server": cnt(H["rebuilt-own-server"])}
    return out


def main():
    bad = 0; runs = sorted(V13.glob("*/*/*/results.jsonl"))
    for f in runs:
        A, s = load(f), json.loads(f.with_name("summary.json").read_text())
        if len(A) != s["questions"] or abs(100 * sum(bool(r["correct"]) for r in A.values()) / len(A) - s["strict"]) > 0.01:
            bad += 1; print("FAIL", f)
    print(f"{len(runs) - bad}/{len(runs)} scored runs: records and summary agree")
    got, path = numbers(), V13 / "paper-numbers.json"
    if "--write" in sys.argv:
        path.write_text(json.dumps(got, indent=1) + "\n")
    same = json.loads(path.read_text()) == got
    print("paper-numbers.json", "recomputed exactly" if same else "DIFFERS")
    sys.exit(1 if bad or not same else 0)


if __name__ == "__main__":
    main()
