#!/usr/bin/env python3
"""Answer-seat replay under the whitepaper's own protocol.

The stored September/v1.1 single-call reports keep, per question, the claims and the reranked
observation excerpts the composer was given. This script rebuilds the composer's payload from them,
swaps only the answer model, and scores with a port of the Rust harness's judge and arithmetic
(varys crates/bench-harness/src/ask.rs and score.rs):

- contract: COMPOSE_PROMPT_ASSEMBLY_V2 as the system message, {question, envelope[, asked_at]} as user
- refusal: first word UNANSWERABLE (is_unanswerable_token); traps are correct iff refused, unjudged;
  answerable questions that were refused are wrong and carry no rubric score
- LongMemEval / LoCoMo: binary JUDGE_PROMPT on {question, gold, hypothesis}, correct iff "yes..."
- BEAM: RUBRIC_JUDGE_PROMPT per checklist (rubric_score = hits/items, strict = all items);
  event_ordering by EVENT_MATCH_PROMPT and (tau+1)/2 x F1; summarization/event_ordering envelopes
  with more than 40 observations go through MAP_PROMPT in 4 time windows first (same answer model)
- judge: gemini-3.7-flash, temperature 0, no reasoning field (the harness sends none)

What it cannot rebuild: the full Parthenon envelope (evidence chains, coverage, plan, validity) and
claim objects longer than 240 characters; the control arm (the original answer model through this
replay) measures what that costs.

    paper_replay.py --bench beam --reports 'glob' ... --data beam_100K.json --arm NAME
        (--answer MODEL [--answer-base-url URL] | --stored) --out DIR
"""
import argparse, asyncio, glob, json, os, re, sys, time
from pathlib import Path

import httpx

sys.path.insert(0, str(Path(__file__).resolve().parent))
import acropolis_contract  # noqa: E402
import pythia_prompt  # noqa: E402

OPENROUTER = "https://openrouter.ai/api/v1"

REDIRECT_PROMPT = ("You check a reply to a question built on a false premise: the question asks about person_asked, but "
                   "the record holds the asked-for thing about someone else (record_is_about). adversarial_answer is that "
                   "thing as the record holds it. Reply yes only if the reply attributes to a person in record_is_about a "
                   "fact that matches adversarial_answer in meaning (wording may differ; correct extra detail is fine). "
                   "Reply no if it names a different person for it, states a different or invented fact, or does not state "
                   "the fact at all. Begin with yes or no, then one sentence.")
JUDGE_PROMPT = ("You judge whether a hypothesis answer is correct given a question and the gold answer. The gold "
                "may list several acceptable forms or alternatives; answer yes if the hypothesis matches ANY "
                "acceptable form. Ignore formatting differences: markdown, casing, spelled-out vs numeric values, "
                "and extra words that do not change the meaning. Reply with exactly one word: yes or no.")
EVENT_MATCH_PROMPT = ("You match events between two numbered lists. For each GOLD event, find the CANDIDATE item that "
                      "describes the same event, if any. A match must be the same real-world event, not merely the "
                      "same topic. Reply with ONLY a JSON array, one entry per GOLD event in order: the 1-based "
                      "candidate number, or 0 if no candidate matches. Use each candidate number at most once. No "
                      "markdown, no commentary.")
RUBRIC_JUDGE_PROMPT = ("You judge a response against a grading checklist. You are given a question, the response, and "
                       "a numbered checklist of required elements. Judge EACH item independently. Judge meaning, not "
                       "wording: an item is satisfied when the response conveys it, regardless of phrasing, order, "
                       "casing, or formatting. Reply with one line per checklist item and nothing else, in the form "
                       "`<number>: yes` or `<number>: no`. Do not add commentary, and do not merge items.")
MAP_PROMPT = ("You extract evidence for a later step. From the numbered conversation excerpts, list every fact "
              "relevant to the question, one fact per line, prefixed with the excerpt's date (YYYY-MM-DD) when it "
              "has one. State only what the excerpts literally say — no interpretation, no combining, and do NOT "
              "answer the question. If nothing is relevant, reply exactly NONE.")


def dumps(v):  # serde_json::to_string: compact, non-ASCII kept
    return json.dumps(v, ensure_ascii=False, separators=(",", ":"))


# --- Pythia handoff: the loop's own model gathers, another model writes the final round --------------

def pythia_parse(reply):
    """Port of pythia protocol::parse_action, reduced to what the final round needs: (kind, text)."""
    start, end = reply.find("{"), reply.rfind("}")
    obj = None
    if start != -1 and end > start:
        text = reply[start:end + 1]
        for t in (text, text.replace("\n", "\\n").replace("\r", "\\r").replace("\t", "\\t")):
            try:
                obj = json.loads(t)
                break
            except ValueError:
                pass
    if not isinstance(obj, dict):
        trimmed = reply.strip()
        if not trimmed or "```compute" in trimmed or "```ask" in trimmed or '"op":' in trimmed:
            return "malformed", ""
        m = trimmed.find('"final"')
        if m != -1:
            rest = trimmed[m + 7:]
            c = rest.find(":")
            if c != -1 and rest[c + 1:].lstrip().startswith('"'):
                body = rest[c + 1:].lstrip()[1:].rstrip()
                for suf in ('"}', '"', '}'):
                    if body.endswith(suf):
                        body = body[:-len(suf)].rstrip()
                        break
                body = body.replace("\\n", "\n").replace('\\"', '"').strip()
                if body:
                    return "final", body
        return "prose", trimmed
    if isinstance(obj.get("final"), str):
        return "final", obj["final"].strip()
    return "act", ""


def pythia_handoff_payload(env_dump, tx):
    """The loop's final-round user message (pythia agent.rs), keys sorted as serde_json without preserve_order."""
    rounds = len(tx.get("rounds") or [])
    return json.dumps({"question": env_dump["question"], "asked_at": env_dump.get("asked_at"),
                       "envelope": env_dump["envelope"], "ask_results": tx.get("ask_results") or [],
                       "compute_results": tx.get("compute_results") or [],
                       "extract_results": tx.get("extract_results") or [], "protocol_notes": [],
                       "round": max(rounds, 1), "final_round": True},
                      ensure_ascii=False, separators=(",", ":"), sort_keys=True)


# --- Ports of the Rust scoring helpers ---------------------------------------------------------

def is_unanswerable_token(answer):
    words = answer.split()
    return bool(words) and words[0].strip("!\"#$%&'()*+,-./:;<=>?@[\\]^_`{|}~").lower() == "unanswerable"


_NUMBERED = re.compile(r"(?:^|\n|,\s*)\s*\d+[.)]\s+")


def split_numbered_items(text):
    return [p.strip(" .,;\n") for p in _NUMBERED.split(text) if p.strip(" .,;\n")]


def count_satisfied(verdict, items):
    seen = [None] * items
    for line in verdict.splitlines():
        line = line.strip().lstrip("-* ")
        if ":" not in line:
            continue
        index, rest = line.split(":", 1)
        try:
            index = int(index.strip().lstrip("#"))
        except ValueError:
            continue
        if index == 0 or index > items:
            continue
        seen[index - 1] = rest.strip().lower().startswith("yes")
    if any(s is None for s in seen):
        return None
    return sum(1 for s in seen if s)


def parse_event_mapping(content, gold, ours):
    start, end = content.find("["), content.rfind("]")
    if start < 0 or end < start:
        return None
    try:
        mapping = json.loads(content[start:end + 1])
    except ValueError:
        return None
    if not isinstance(mapping, list) or len(mapping) != gold or not all(isinstance(c, int) and c >= 0 for c in mapping):
        return None
    used = [False] * ours
    for c in mapping:
        if c > ours:
            return None
        if c:
            if used[c - 1]:
                return None
            used[c - 1] = True
    return mapping


def kendall_tau(seq):
    n = len(seq)
    if n < 2:
        return None
    c = d = 0
    for i in range(n):
        for j in range(i + 1, n):
            if seq[j] > seq[i]:
                c += 1
            elif seq[j] < seq[i]:
                d += 1
    return (c - d) / (n * (n - 1) / 2)


def event_ordering_score(gold_events, our_items, mapping):
    if gold_events == 0 or our_items == 0 or len(mapping) != gold_events:
        return 0.0
    matched = [c for c in mapping if c]
    if not matched:
        return 0.0
    p, r = len(matched) / our_items, len(matched) / gold_events
    f1 = 2 * p * r / (p + r)
    t = kendall_tau(matched)
    return (0.5 if t is None else (t + 1) / 2) * f1


# --- Data ---------------------------------------------------------------------------------------

def lme_asked_at(text):  # "2023/05/30 (Tue) 23:40" -> "2023-05-30T23:40:00Z"
    m = re.match(r"(\d{4})/(\d{1,2})/(\d{1,2}) \(\w+\) (\d{1,2}):(\d{2})", text)
    y, mo, d, h, mi = (int(x) for x in m.groups())
    return f"{y:04d}-{mo:02d}-{d:02d}T{h:02d}:{mi:02d}:00Z"


def load_dataset(bench, path):
    data = json.load(open(path))
    out = {}
    if bench == "lme":
        for q in data:
            out[q["question_id"]] = {"text": q["question"], "asked_at": lme_asked_at(q["question_date"]), "rubric": []}
    elif bench == "locomo":
        for conv in data:
            for i, q in enumerate(conv["qa"]):
                out[f"{conv['sample_id']}:qa{i}"] = {"text": q["question"], "asked_at": None, "rubric": []}
    else:
        for conv in data["conversations"]:
            qs = conv["questions"]
            if isinstance(qs, str):
                import ast
                qs = ast.literal_eval(qs)
            for q in qs:
                out[q["id"]] = {"text": q["text"], "asked_at": None, "rubric": list(q.get("rubric") or [])}
    return out


def load_reports(patterns):
    rows, files = {}, []
    for pattern in patterns:
        for path in sorted(glob.glob(pattern)):
            if ".judge_" in path:
                continue
            d = json.load(open(path))
            if d.get("compose_contract") != "assembly_v2":
                raise SystemExit(f"{path}: contract {d.get('compose_contract')}, expected assembly_v2")
            files.append(path)
            for q in d["questions"]:
                if q["question_id"] in rows:
                    raise SystemExit(f"duplicate {q['question_id']} in {path}")
                rows[q["question_id"]] = q
    return rows, files


def envelope(q):
    """The composer view, rebuilt from the report (Parthenon envelope field names)."""
    claims = [{"claim_id": c.get("claim_id"), "type": c.get("claim_type"), "subject": c.get("subject"),
               "object": c.get("object"), "valid_time": {"from": c.get("valid_from")}, "status": c.get("status")}
              for c in q.get("claims") or []]
    observations = [{"observation_id": o.get("observation_id"), "source_object_id": o.get("source_object_id"),
                     "occurred_at": o.get("occurred_at"), "excerpt": o.get("excerpt")}
                    for o in q.get("observations") or []]
    return {"answer_type": q.get("answer_type"), "claims": claims, "observations": observations}


# --- Model calls --------------------------------------------------------------------------------

class Client:
    def __init__(self, model, base_url, cache, concurrency, timeout, temperature, max_tokens, effort=None):
        self.model, self.base_url, self.temperature, self.max_tokens = model, base_url or OPENROUTER, temperature, max_tokens
        self.effort = effort
        self.cache_path, self.cache = cache, {}
        if cache.exists():
            for line in cache.read_text().splitlines():
                r = json.loads(line)
                self.cache[r["key"]] = r
        self.sem = asyncio.Semaphore(concurrency)
        key = os.environ.get("OPENROUTER_API_KEY", "").strip() if self.base_url == OPENROUTER else "local"
        self.http = httpx.AsyncClient(base_url=self.base_url, timeout=timeout, headers={"Authorization": f"Bearer {key}"})
        self.usd = sum(r.get("usd", 0) for r in self.cache.values())

    async def complete(self, key, system, user):
        if key in self.cache:
            return self.cache[key]["text"]
        body = {"model": self.model, "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
                "usage": {"include": True}}
        if self.temperature is not None:
            body["temperature"] = self.temperature
        if self.max_tokens:
            body["max_tokens"] = self.max_tokens
        if self.effort:  # OpenRouter's unified field; vLLM takes reasoning_effort
            body.update({"reasoning": {"effort": self.effort}} if self.base_url == OPENROUTER else {"reasoning_effort": self.effort})
        async with self.sem:
            last = None
            for attempt in range(6):
                try:
                    t0 = time.monotonic()
                    r = await self.http.post("/chat/completions", json=body)
                    if r.status_code in (429, 500, 502, 503, 504):
                        raise RuntimeError(f"HTTP {r.status_code}: {r.text[:200]}")
                    r.raise_for_status()
                    data = r.json()
                    if "choices" not in data:
                        raise RuntimeError(f"no choices: {str(data)[:200]}")
                    text = (data["choices"][0]["message"].get("content") or "").strip()
                    u = data.get("usage") or {}
                    rec = {"key": key, "text": text, "in": u.get("prompt_tokens"), "out": u.get("completion_tokens"),
                           "usd": u.get("cost") or 0, "ms": round(1000 * (time.monotonic() - t0))}
                    self.cache[key] = rec
                    self.usd += rec["usd"]
                    with self.cache_path.open("a") as f:
                        f.write(json.dumps(rec, ensure_ascii=False) + "\n")
                    return text
                except Exception as e:  # noqa: BLE001
                    last = e
                    await asyncio.sleep(min(60, 4 * 2 ** attempt))
            raise RuntimeError(f"{key}: {last}")


# --- The question pipeline ----------------------------------------------------------------------

async def map_reduce(answerer, qid, text, env):
    obs = env["observations"]
    if len(obs) <= 40:
        return None
    ordered = sorted(obs, key=lambda o: o.get("occurred_at") or "~")
    per = -(-len(ordered) // 4)
    digests = []
    for w, window in enumerate([ordered[i:i + per] for i in range(0, len(ordered), per)]):
        days = [(o.get("occurred_at") or "")[:10] or None for o in (window[0], window[-1])]
        span = f"{days[0]} to {days[1]}" if all(days) else "undated"
        user = dumps({"question": text, "excerpts": [f"{i + 1}. [{o.get('occurred_at') or '?'}] {o.get('excerpt') or ''}"
                                                       for i, o in enumerate(window)]})
        try:
            digest = await answerer.complete(f"map|{qid}|{w}", MAP_PROMPT, user)
        except RuntimeError:
            return None
        if digest.strip().lower() != "none":
            digests.append({"period": span, "excerpt": digest.strip()})
    if not digests:
        return None
    out = dict(env)
    out["observations"] = digests
    out["observations_digested"] = True
    return out


async def one(args, qid, row, meta, answerer, judge):
    cat = row["source_category"] if args.bench == "beam" else row["category"]
    trap = row["category"] == "abstention"
    rec = {"question_id": qid, "category": row["category"], "source_category": row["source_category"], "gold": row["gold"]}
    if args.stored:
        answer = row.get("hypothesis") or ""
    elif args.pythia_tx:
        txp, envp = Path(args.pythia_tx) / f"{qid}.json", Path(args.pythia_env) / f"{qid}.json"
        if not txp.exists() or not envp.exists():
            rec["handoff_missing"] = True
            answer = row.get("hypothesis") or ""
        else:
            tx, env_dump = json.load(open(txp)), json.load(open(envp))
            loop_answer = (tx.get("answer") or "").strip()
            rec["loop_answer"] = loop_answer
            rec["loop_rounds"] = len(tx.get("rounds") or [])
            if args.keep_loop_refusal and loop_answer and is_unanswerable_token(loop_answer):
                answer, rec["kept_loop_refusal"] = loop_answer, True
            else:
                try:
                    reply = await answerer.complete(f"handoff|{qid}", pythia_prompt.PROMPT, pythia_handoff_payload(env_dump, tx))
                    kind, answer = pythia_parse(reply)
                    rec["handoff_kind"] = kind
                except RuntimeError as e:
                    rec["compose_error"] = str(e)[:200]
                    answer = ""
    else:
        env = envelope(row)
        view = env
        if args.bench == "beam" and row["source_category"] in ("summarization", "event_ordering"):
            view = await map_reduce(answerer, qid, meta["text"], env) or env
        payload = {"question": meta["text"], "envelope": view}
        if meta["asked_at"] and args.bench == "lme":
            payload["asked_at"] = meta["asked_at"]
        try:
            answer = await answerer.complete(f"answer|{qid}", contract(args), dumps(payload))
        except RuntimeError as e:
            rec["compose_error"] = str(e)[:200]
            answer = ""
    if args.answers_only:
        return {"question_id": qid}
    abstained = bool(answer) and is_unanswerable_token(answer)
    correct = abstained if trap else False
    # attrib-ab r2, rule of 2026-12-19 (default on; --no-corrected-person-rule scores the text alone, as before). Reads
    # Pythia's structured outcome unknowns.corrected_person (carried on the report row by make_reports.py),
    # never the reply's text, to decide that the reply IS that outcome:
    # - trap: correct only if the outcome names, in on_record_for, the person the evidence turns were said by (other
    #   than the person asked) AND the judge finds the reply's fact about them matches the trap's adversarial_answer.
    #   A wrong or invented redirect is wrong. With no adversarial_answer to check against, it cannot be correct.
    # - answerable: wrong, and counted as declined (abstained) with UNANSWERABLE.
    nor = None if args.no_corrected_person_rule else row.get("corrected_person")
    if nor:
        abstained = True
        rec["corrected_person"] = nor
        correct = False
        if trap:
            others = [p for p in (row.get("evidence_speakers") or []) if p != nor.get("person_asked")]
            named = [p for p in others if p in (nor.get("belongs_to") or [])]
            adv = row.get("adversarial_answer") or ""
            rec["redirect_person_ok"] = bool(named)
            rec["redirect_fact_ok"] = None
            if named and adv:
                user = dumps({"question": meta["text"], "person_asked": nor.get("person_asked"), "record_is_about": named,
                              "adversarial_answer": adv, "reply": answer})
                verdict = await judge.complete(f"redirect|{qid}|{args.arm}", REDIRECT_PROMPT, user)
                rec["redirect_fact_ok"] = verdict.strip().lower().startswith("yes")
            correct = bool(named) and rec["redirect_fact_ok"] is True
    # glm-premise gate (2026-12-21; default on; --no-premise-rule scores the text alone). Reads Pythia's
    # structured outcome unknowns.premise_not_on_record (carried on the report row by glm-premise/build.py), never the
    # reply's text, exactly as corrected_person is read: trap + non-null -> correct (refused); answerable + non-null ->
    # wrong, counted as declined. The corrected-person rule above is unchanged and takes precedence when both are set.
    pnr = None if args.no_premise_rule else row.get("premise_not_on_record")
    if pnr and not nor:
        abstained = True
        rec["premise_not_on_record"] = pnr
        correct = bool(trap)
    rubric_score = None
    if not trap and not abstained:
        if row["source_category"] == "event_ordering" and args.bench == "beam":
            gold_items = split_numbered_items(row["gold"].split("as follows:")[-1])
            ours = split_numbered_items(answer)
            if not gold_items or not ours:
                rubric_score = 0.0
            else:
                user = dumps({"gold": [f"{i + 1}. {t}" for i, t in enumerate(gold_items)],
                              "candidates": [f"{i + 1}. {t}" for i, t in enumerate(ours)]})
                verdict = await judge.complete(f"judge|{qid}|{args.arm}", EVENT_MATCH_PROMPT, user)
                mapping = parse_event_mapping(verdict, len(gold_items), len(ours))
                if mapping is None:
                    rec["rubric_failure"] = True
                else:
                    rubric_score = event_ordering_score(len(gold_items), len(ours), mapping)
                    correct = rubric_score >= 1.0 - 2.220446049250313e-16
        elif meta["rubric"]:
            user = dumps({"question": meta["text"], "checklist": meta["rubric"], "response": answer})
            verdict = await judge.complete(f"judge|{qid}|{args.arm}", RUBRIC_JUDGE_PROMPT, user)
            hits = count_satisfied(verdict, len(meta["rubric"]))
            if hits is None:
                rec["rubric_failure"] = True
            else:
                rubric_score = hits / len(meta["rubric"])
                correct = hits == len(meta["rubric"])
        else:
            user = dumps({"question": meta["text"], "gold": row["gold"], "hypothesis": answer})
            verdict = await judge.complete(f"judge|{qid}|{args.arm}", JUDGE_PROMPT, user)
            correct = verdict.strip().lower().startswith("yes")
    rec.update(hypothesis=answer, abstained=abstained, correct=correct, rubric_score=rubric_score,
               stored_correct=row["correct"], stored_rubric_score=row.get("rubric_score"))
    return rec


ATTRIBUTION = ("CHECK WHO IT IS ABOUT: when the question names a person, the material must state the fact about THAT person. "
               "If it states it about someone else (another speaker, a friend, a relative), the material does not cover the question: "
               "reply UNANSWERABLE. Never move a fact from one person to another, even when the question's wording assumes it. ")
REFUSAL_END = "never a hedge and never an explanation of what is missing. "


def contract(args):
    if not args.attribution_clause:
        return acropolis_contract.ASSEMBLY_V2
    assert REFUSAL_END in acropolis_contract.ASSEMBLY_V2
    return acropolis_contract.ASSEMBLY_V2.replace(REFUSAL_END, REFUSAL_END + ATTRIBUTION, 1)


def summarize(rows):
    n = len(rows)
    strict = sum(r["correct"] for r in rows) / n
    traps = [r for r in rows if r["category"] == "abstention"]
    rub = [r["rubric_score"] for r in rows if r["rubric_score"] is not None]
    out = {"questions": n, "strict": round(100 * strict, 2),
           "traps_refused": f"{sum(r['abstained'] for r in traps)}/{len(traps)}",
           "answerable_declined": sum(1 for r in rows if r["category"] != "abstention" and r["abstained"]),
           "empty_answers": sum(1 for r in rows if not r["hypothesis"]),
           "rubric_failures": sum(1 for r in rows if r.get("rubric_failure"))}
    if rub:
        out["own_protocol"] = round(100 * sum(rub) / len(rub), 2)
        out["own_protocol_rows"] = len(rub)
    out["stored_strict"] = round(100 * sum(r["stored_correct"] for r in rows) / n, 2)
    by = {}
    for r in rows:
        by.setdefault(r["source_category"], []).append(r["correct"])
    out["by_category_strict"] = {k: round(100 * sum(v) / len(v), 1) for k, v in sorted(by.items())}
    return out


async def run(args):
    rows, files = load_reports(args.reports)
    meta = load_dataset(args.bench, args.data)
    missing = [q for q in rows if q not in meta]
    if missing:
        raise SystemExit(f"{len(missing)} report questions not in the dataset, e.g. {missing[:3]}")
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    judge = Client("google/gemini-3.7-flash", None, out / "calls-judge.jsonl", args.judge_concurrency, 300, 0, None)
    answerer = None if args.stored else Client(args.answer, args.answer_base_url, out / "calls-answer.jsonl",
                                                args.answer_concurrency, args.answer_timeout, args.temperature,
                                                args.max_tokens, args.reasoning_effort)
    order = sorted(rows)
    if args.limit:
        order = order[:args.limit]
    started = time.time()
    results = await asyncio.gather(*(one(args, q, rows[q], meta[q], answerer, judge) for q in order))
    if args.answers_only:
        print(f"answers cached for {len(results)} questions in {round(time.time() - started)}s")
        return
    with (out / "results.jsonl").open("w") as f:
        for r in results:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    summary = summarize(results)
    summary.update(bench=args.bench, arm=args.arm, answer=None if args.stored else args.answer,
                   stored_answers=args.stored, temperature=args.temperature, report_files=len(files),
                   judge="google/gemini-3.7-flash (temperature 0, no reasoning field)",
                   usd=round(judge.usd + (answerer.usd if answerer else 0), 4), seconds=round(time.time() - started))
    (out / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    print(json.dumps({k: summary.get(k) for k in ("bench", "arm", "questions", "strict", "own_protocol", "stored_strict",
                                                     "traps_refused", "answerable_declined", "empty_answers", "usd")}))


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--bench", choices=["lme", "locomo", "beam"], required=True)
    p.add_argument("--reports", nargs="+", required=True)
    p.add_argument("--data", required=True)
    p.add_argument("--arm", required=True)
    p.add_argument("--answer")
    p.add_argument("--answer-base-url")
    p.add_argument("--pythia-tx", help="Pythia transcript dir: the answer model writes the loop's final round")
    p.add_argument("--pythia-env", help="VARYS_DUMP_ENVELOPES dir from the same run")
    p.add_argument("--keep-loop-refusal", action="store_true", help="keep the loop's own UNANSWERABLE")
    p.add_argument("--stored", action="store_true", help="re-judge the stored answers instead of answering")
    p.add_argument("--no-premise-rule", action="store_true",
                   help="glm-premise: score the reply text alone, ignoring unknowns.premise_not_on_record (the rule is on by default)")
    p.add_argument("--no-corrected-person-rule", action="store_true",
                   help="attrib-ab r2: score the reply text alone, ignoring unknowns.corrected_person (the rule is on by default)")
    p.add_argument("--temperature", type=float, default=0.0, help="the harness sends 0; pass -1 for the server default")
    p.add_argument("--max-tokens", type=int, default=0)
    p.add_argument("--reasoning-effort", help="answer model reasoning effort (low/medium/high); omitted = model default")
    p.add_argument("--attribution-clause", action="store_true", help="test: add the speaker-attribution refusal clause after the refusal rule")
    p.add_argument("--answer-concurrency", type=int, default=16)
    p.add_argument("--answer-timeout", type=float, default=600)
    p.add_argument("--judge-concurrency", type=int, default=24)
    p.add_argument("--limit", type=int, default=0)
    p.add_argument("--answers-only", action="store_true", help="generate and cache answers, judge nothing")
    p.add_argument("--out", required=True)
    args = p.parse_args()
    if args.temperature is not None and args.temperature < 0:
        args.temperature = None
    if not args.stored and not args.answer:
        p.error("--answer or --stored")
    asyncio.run(run(args))


if __name__ == "__main__":
    main()
