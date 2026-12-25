"""Copy the v1.3 per-question records into the research repo with dataset text withheld, as package_v12.py does:
`gold` becomes {chars, sha256, withheld}; everything else is verbatim.
usage: python3 -I package_v13.py HEADLINE_DIR REPO"""
import hashlib, json, shutil, sys
from pathlib import Path

H, REPO = Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve()
DST = REPO / "reproduction/reports/one-answer-model-2026-12"
BENCH = {"lme": "longmemeval", "locomo": "locomo", "beam": "beam"}
# published set -> (source folder, benchmarks)
SETS = {
    "scored/answer-fields": ("paper/judge/{b}/strict-final-1", "lme locomo beam"),      # refusals read from the answer's fields
    "scored/reply-text": ("paper/judge/{b}/paperrule-final-1", "lme locomo beam"),      # v1.2's scoring: the reply text alone
    "scored/contradictions-pass-2": ("paper/judge/{b}/strict-contrafinal-2", "beam"),
    "scored/contradictions-pass-3": ("paper/judge/{b}/strict-contrafinal-3", "beam"),
    "model-swap/v12-combination": ("judge/{b}/strict-thorough-cp", "lme locomo beam"),  # 20 December: Gemma and Inkling, as in v1.2
    "model-swap/one-model": ("{swap}", "lme locomo beam"),                              # the same record, Glimmer alone
    "own-server/hosted-again": ("pod/judge/{b}/strict-hosted2", "lme locomo beam"),     # the same 300, asked again at the host
    "own-server/own-server": ("pod/judge/{b}/strict-pod", "lme locomo beam"),           # the same 300, on our server
    "own-server/rebuilt-hosted": ("pod/judge/{b}/strict-podh", "lme locomo beam"),      # five conversations rebuilt, hosted models
    "own-server/rebuilt-own-server": ("pod/judge/{b}/strict-podx", "lme locomo beam"),  # the same five, our server
}


def hide(s):
    if s is None or isinstance(s, dict):
        return s
    s = str(s)
    return {"chars": len(s), "sha256": hashlib.sha256(s.encode()).hexdigest(), "withheld": "dataset text; see README"}


if DST.exists():
    shutil.rmtree(DST)
n = 0
for name, (src, benches) in SETS.items():
    for b in benches.split():
        d = H / src.format(b=b, swap="glm-check/judge/lme/strict-lme-glm" if b == "lme" else f"glm-full/judge/{b}/strict-glm")
        if not (d / "results.jsonl").exists():
            print("absent", d); continue
        out = DST / name / BENCH[b]; out.mkdir(parents=True)
        with open(out / "results.jsonl", "w") as w:
            for line in open(d / "results.jsonl"):
                r = json.loads(line)
                for k in ("gold", "adversarial_answer"):
                    if k in r:
                        r[k] = hide(r[k])
                w.write(json.dumps(r, ensure_ascii=False) + "\n")
        shutil.copy(d / "summary.json", out / "summary.json"); n += 1
print(n, "scored runs ->", DST)
