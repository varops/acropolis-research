"""Local referee test (2026-11-23): Gemma and Inkling both answer; Inkling makes one more pass to settle them.

usage: referee.py --bench lme|locomo|beam --out runs/referee [--referee inkling|gemma] [--limit N]
(--subset disagree: only questions where Gemma and Inkling disagree about refusing, or Inkling is blank; writes only
 report_referee.json for those rows. --referee gemini: Gemini 3.7 Flash settles, harness answer settings.
 --referee gemma: Gemma 4 31B settles instead, paper settings: temperature 0, no reasoning field, no token cap;
 writes only report_referee.json.)

Inputs are the live single-call reports on the same Gemma brains and retrieval:
  Inkling = ask_core_inkA_* (November), Gemma = ask_core_owned_* (September).
Rule, label-free: when both drafts are UNANSWERABLE, the refusal stands with no call. Otherwise Inkling
reads the Inkling run's evidence envelope plus both drafts (unlabelled, order fixed per question by a hash)
and writes the final answer under the unchanged assembly_v2 contract plus a review rule.
Writes stand-in reports (compose_contract assembly_v2) for four arms so paper_replay.py --stored judges
them all under one judge: referee, inkling, gemma, veto (Gemma's refusal stands, else Inkling).
"""
import argparse, asyncio, glob, hashlib, json, sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
try:
    import acropolis_contract  # noqa: E402
except ImportError:  # not redistributed; see README
    acropolis_contract = None
from paper_replay import Client, dumps, envelope, is_unanswerable_token, load_dataset, lme_asked_at, map_reduce  # noqa: E402,F401

REVIEW = (" REVIEW: the input also carries `drafts`, answers that two other readers wrote from this same material. "
          "Either, both or neither may be right. Do not trust a draft: check it against the material. A draft that "
          "answers may fill a gap the material leaves, or move a fact from one person to another; a draft that replies "
          "UNANSWERABLE may have missed evidence that is there. Write the final answer yourself under every rule above, "
          "using the drafts only as leads, and reply with the final answer only.")
LIVE = {"lme": "lme", "locomo": "loco", "beam": "beam"}
DATA = {"lme": "longmemeval_s.json", "locomo": "locomo10.json", "beam": "beam_100K.json"}


def load(bench, fam):
    rows = {}
    for p in sorted(glob.glob(f"runs/live/{LIVE[bench]}/lon[12]/ask_{fam}_[0-9]*.json")):
        if "_eff" in p:
            continue
        d = json.load(open(p))
        assert d.get("compose_contract") == "assembly_v2", p
        for q in d["questions"]:
            rows[q["question_id"]] = q
    return rows


def refused(q):
    a = (q.get("hypothesis") or "").strip()
    return bool(a) and is_unanswerable_token(a)


async def main():
    p = argparse.ArgumentParser()
    p.add_argument("--bench", choices=list(LIVE), required=True)
    p.add_argument("--out", required=True)
    p.add_argument("--limit", type=int, default=0)
    p.add_argument("--concurrency", type=int, default=24)
    p.add_argument("--referee", choices=["inkling", "gemma", "gemini"], default="inkling")
    p.add_argument("--inkling-family", default="core_inkA", help="Inkling draft source (core_inkAv12 = live v1.2 run, default sampling)")
    p.add_argument("--gemma-family", default="core_owned", help="Gemma draft source: core_owned (single call) or agentic_gemL (Gemma loop)")
    p.add_argument("--referee-url", default="", help="self-hosted Inkling (OpenAI wire, e.g. http://127.0.0.1:18101/v1): timed referee calls")
    p.add_argument("--ids-file", default="", help="restrict to these question ids (one per line)")
    p.add_argument("--subset", choices=["all", "disagree"], default="all")
    a = p.parse_args()
    out = Path(a.out) / a.bench
    out.mkdir(parents=True, exist_ok=True)
    I, G = load(a.bench, a.inkling_family), load(a.bench, a.gemma_family)
    meta = load_dataset(a.bench, f"data-all/{DATA[a.bench]}")
    ids = sorted(set(I) & set(G))
    if a.subset == "disagree":
        ids = [q for q in ids if refused(I[q]) != refused(G[q]) or not (I[q].get("hypothesis") or "").strip()]
    if a.ids_file:
        keep = set(Path(a.ids_file).read_text().split())
        ids = [q for q in ids if q in keep]
    if a.limit:
        ids = ids[:a.limit]
    if a.referee == "gemini":
        ref = Client("google/gemini-3.7-flash", None, out / "calls-referee.jsonl", a.concurrency, 1800, 0.0, 0, None)
    elif a.referee == "gemma":
        ref = Client("google/gemma-4-31b-it", None, out / "calls-referee.jsonl", a.concurrency, 1800, 0.0, 0, None)
    elif a.referee_url:
        ref = Client("inkling-2-mini", a.referee_url, out / "calls-referee.jsonl", a.concurrency, 1800, None, 32000, "medium")
    else:
        ref = Client("thinkingmachines/inkling-2-mini", None, out / "calls-referee.jsonl", a.concurrency, 1800, None, 32000, "medium")
    system = acropolis_contract.ASSEMBLY_V2 + REVIEW

    async def settle(qid):
        i, g = I[qid], G[qid]
        if refused(i) and refused(g):
            return qid, "UNANSWERABLE", {"referee": "both_refused"}
        drafts = [(g.get("hypothesis") or "").strip() or "(no answer)", (i.get("hypothesis") or "").strip() or "(no answer)"]
        if hashlib.sha256(qid.encode()).digest()[0] & 1:
            drafts.reverse()
        env = envelope(i)
        view = env
        if a.bench == "beam" and i["source_category"] in ("summarization", "event_ordering"):
            view = await map_reduce(ref, qid, meta[qid]["text"], env) or env
        payload = {"question": meta[qid]["text"], "envelope": view, "drafts": drafts}
        if a.bench == "lme" and meta[qid]["asked_at"]:
            payload["asked_at"] = meta[qid]["asked_at"]
        try:
            ans = await ref.complete(f"referee|{qid}", system, dumps(payload))
            return qid, ans, {"referee": "called"}
        except RuntimeError as e:
            return qid, "", {"referee": "error", "error": str(e)[:200]}

    settled = dict((q, (ans, m)) for q, ans, m in await asyncio.gather(*(settle(q) for q in ids)))

    def write(arm, pick):
        qs = []
        for q in ids:
            row, extra = pick(q)
            qs.append(dict(row, **extra))
        (out / f"report_{arm}.json").write_text(json.dumps({"compose_contract": "assembly_v2", "arm": arm, "questions": qs}, ensure_ascii=False))

    write("referee", lambda q: (I[q], {"hypothesis": settled[q][0], **settled[q][1], "inkling_draft": I[q].get("hypothesis"), "gemma_draft": G[q].get("hypothesis")}))
    if a.referee != "inkling" or a.subset != "all":
        pass
    else:
      write("inkling", lambda q: (I[q], {}))
      write("gemma", lambda q: (dict(I[q], hypothesis=G[q].get("hypothesis")), {}))
      write("veto", lambda q: (dict(I[q], hypothesis=G[q].get("hypothesis")) if (refused(G[q]) or not (I[q].get("hypothesis") or "").strip()) else I[q], {}))
    calls = sum(1 for v in settled.values() if v[1]["referee"] == "called")
    errs = sum(1 for v in settled.values() if v[1]["referee"] == "error")
    blank = sum(1 for v in settled.values() if v[1]["referee"] == "called" and not v[0].strip())
    print(json.dumps({"bench": a.bench, "questions": len(ids), "referee_calls": calls, "errors": errs, "blank": blank, "usd": round(ref.usd, 4)}))


if __name__ == "__main__":
    asyncio.run(main())
