"""Copy the v1.2 per-question records into the research repo, dataset text withheld (repo policy: each question's
`gold` and each observation's `excerpt` become {chars, sha256, withheld}; everything else verbatim).
usage: python3 -I replay/package_v12.py RESEARCH_REPO   (run from the bundle root)"""
import hashlib, json, re, shutil, sys
from pathlib import Path

REPO = Path(sys.argv[1]).resolve()
DST = REPO / "reproduction/reports/answer-seat-2026-11"
BENCH = {"lme": "longmemeval", "loco": "locomo", "locomo": "locomo", "beam": "beam"}
LIVE_FAMILIES = ["core_gemSv12", "core_inkAv12", "agentic_gemL", "agentic_inkAv12", "agentic_upgv12", "core_inkBv12"]
# published set name -> bundle run dir (each holds <bench>/<arm>/{results.jsonl,summary.json})
SCORED = {
    "replay-answer-seat": "runs/paper",            # Table 5 (September evidence, answer seat only)
    "replay-clause": "runs/attr",                  # attribution clause (September evidence)
    "replay-settle": "runs/referee",               # settling variants on September drafts
    "replay-settle-gemma": "runs/referee-gemma",   # Gemma as the settling model
    "replay-settle-gemloop": "runs/referee-gemL",  # September replay, Gemma loop draft
    "replay-rent": "runs/referee-rent",            # rental on September drafts
    "live-rejudge": "runs/rejudge-v12",            # control, Inkling loop, Inkling retrieves (live answers re-judged)
    "live-settle-single": "runs/referee-v12",      # single-call drafts: Gemma, Inkling, settled, veto
    "live-settle-gemloop": "runs/referee-v12-gemL",  # Gemma loop draft
    "live-rent-single": "runs/referee-rent-v12/single",
    "live-rent-gemloop": "runs/referee-rent-v12/gemL",
}
WITHHELD = "dataset text; see README"


def hide(s):
    if s is None or isinstance(s, dict):
        return s
    s = str(s)
    return {"chars": len(s), "sha256": hashlib.sha256(s.encode()).hexdigest(), "withheld": WITHHELD}


def redact_report(d):
    for q in d.get("questions", []):
        q["gold"] = hide(q.get("gold"))
        for o in q.get("observations") or []:
            if "excerpt" in o:
                o["excerpt"] = hide(o["excerpt"])
    return d


def main():
    if DST.exists():
        shutil.rmtree(DST)
    n_rep = n_set = 0
    pat = re.compile(r"^ask_(%s)_\d+_\d+(_p\d+)?\.json$" % "|".join(LIVE_FAMILIES))
    for b in ["lme", "loco", "beam"]:
        for box in ["lon1", "lon2"]:
            src = Path(f"runs/live/{b}/{box}")
            out = DST / "live-reports" / BENCH[b] / box
            out.mkdir(parents=True, exist_ok=True)
            for f in sorted(src.iterdir()):
                if pat.match(f.name):
                    d = redact_report(json.loads(f.read_text()))
                    (out / f.name).write_text(json.dumps(d, indent=1, ensure_ascii=False) + "\n")
                    n_rep += 1
    for name, src in SCORED.items():
        for res in sorted(Path(src).glob("*/*/results.jsonl")):
            b, arm = res.parts[-3], res.parts[-2]
            out = DST / "scored" / name / BENCH[b] / arm
            out.mkdir(parents=True, exist_ok=True)
            with open(out / "results.jsonl", "w") as w:
                for line in open(res):
                    r = json.loads(line)
                    r["gold"] = hide(r.get("gold"))
                    w.write(json.dumps(r, ensure_ascii=False) + "\n")
            shutil.copy(res.with_name("summary.json"), out / "summary.json")
            n_set += 1
    shutil.copy("runs/v12-paper-numbers.json", DST / "paper-numbers.json")
    print(f"{n_rep} live reports, {n_set} scored runs -> {DST}")


main()
