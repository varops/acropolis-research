"""Stand-in report of the live Gemini-loop answers (agentic_upgrade) on the disagreement questions, so the replay
judge scores them on the same basis as the referee arms. usage: upgrade_report.py BENCH OUTDIR [INKLING_FAMILY GEMMA_FAMILY UPGRADE_FAMILY]"""
import json, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
from referee import load, refused  # noqa: E402
b, out = sys.argv[1], Path(sys.argv[2]) / sys.argv[1]
out.mkdir(parents=True, exist_ok=True)
fi, fg, fu = sys.argv[3:6] if len(sys.argv) >= 6 else ("core_inkA", "core_owned", "agentic_upgrade")
I, G, U = load(b, fi), load(b, fg), load(b, fu)
ids = [q for q in sorted(set(I) & set(G) & set(U)) if refused(I[q]) != refused(G[q]) or not (I[q].get("hypothesis") or "").strip()]
qs = [dict(I[q], hypothesis=U[q].get("hypothesis")) for q in ids]
(out / "report_upgrade.json").write_text(json.dumps({"compose_contract": "assembly_v2", "arm": "upgrade", "questions": qs}, ensure_ascii=False))
print(b, len(qs))
