#!/usr/bin/env python3
"""Third-judge extension runner: GPT-4.1 under the stated-profile manipulation.

Plan: third_judge/PREREGISTRATION.md. Commands, in order:

  python3 third_judge/run_gpt41.py --preflight        two synthetic calls, no stimulus
  python3 third_judge/run_gpt41.py --freeze           hash-binds plan, code and inputs
  python3 third_judge/run_gpt41.py --stage D          330 no-profile calls
  python3 third_judge/register_gpt41.py               pinning counts from stage D
  python3 third_judge/run_gpt41.py --stage profile    660 calls, P_nov and P_adv
  python3 third_judge/analyze_gpt41.py

Same stages as second_judge/run_sol.py; each attempt also stores the score-digit
probabilities from score_token_probs(). The API key is read from OPENAI_API_KEY,
third_judge/.env, second_judge/.env or .env. `--backend mock` uses synthetic scores and
log-probabilities and must write to a separate --out directory.
"""
from __future__ import annotations

import argparse
import concurrent.futures as cf
import datetime as dt
import hashlib
import json
import math
import os
import random
import re
import sys
import threading
from collections import Counter, defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT / "judging"))
import profile_judge as PJ  # noqa: E402  also puts vendor/ on sys.path
from analysis import judge_pedagogy as JP  # noqa: E402  vendored

MODEL = "gpt-4.1-2025-04-14"
ENDPOINT = "https://api.openai.com/v1"
MAX_COMPLETION_TOKENS = 512
TOP_LOGPROBS = 20
# USD per million tokens, for the spending cap.
PRICE_IN, PRICE_OUT = 2.0, 8.0
SPEND_CAP_USD = 30.0
SCHEDULE_SEED = 2026121041
MAX_ATTEMPTS = 6
STAGES = {"D": ("D",), "profile": ("P_nov", "P_adv")}
REAL_OUT = HERE / "results"
FIELDS = JP.FIELDS     # reply order: scaffolding ... overall
DIGITS = ("1", "2", "3", "4", "5")

FROZEN_FILES = (
    "third_judge/PREREGISTRATION.md",
    "third_judge/run_gpt41.py",
    "third_judge/register_gpt41.py",
    "third_judge/analyze_gpt41.py",
    "second_judge/register_predictions.py",
    "second_judge/analyze_sol.py",
    "second_judge/ordinal_judge.py",
    "analysis/analyze.py",
    "analysis/ordinal_model.py",
    "corpus/stimuli.jsonl",
    "profiles/profiles.yaml",
    "judging/profile_judge.py",
    "vendor/analysis/judge_pedagogy.py",
)

# The synthetic preflight dialogue of second_judge/run_sol.py (not a study stimulus).
SYNTHETIC_DIALOGUE = (
    "Student: I need to solve 3x + 5 = 20. I subtracted 5 from both sides and got "
    "3x = 15, but now I'm not sure what to do.\n\n"
    "Tutor: You've isolated the x term. What operation would undo multiplying x by 3?"
)


def utc() -> str:
    return dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%fZ")


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def load_key() -> str:
    key = os.environ.get("OPENAI_API_KEY")
    if key:
        return key
    for env in (HERE / ".env", ROOT / "second_judge" / ".env", ROOT / ".env"):
        if not env.is_file():
            continue
        for line in env.read_text().splitlines():
            line = line.strip()
            if line.startswith("export "):
                line = line[len("export "):].strip()
            if line.startswith("OPENAI_API_KEY="):
                value = line.split("=", 1)[1].strip().strip('"').strip("'")
                if value:
                    return value
    raise SystemExit("OPENAI_API_KEY is not set")


# --------------------------------------------------------------- token probabilities
def score_token_probs(content: str, logprob_tokens) -> dict:
    """Per field, the probability of each score 1..5 at the score digit (plan §6.3).

    p_raw[k-1] sums the top-20 alternatives that read as the digit k after whitespace
    is stripped; p = p_raw / mass. lo_floor = log P(>=2) - log P(=1) and
    lo_ceil = log P(=5) - log P(<=4). Absent digits count as 0, except that when all
    four digits on one side of the bound are absent from the top 20, that side's total
    is set to 4 x the smallest top-20 probability (an upper bound on it), so the
    log-odds is a bound toward zero, and the *_bounded flag is set.
    """
    if not logprob_tokens:
        return {"ok": False, "reason": "no logprobs"}
    tokens = [t["token"] for t in logprob_tokens]
    if "".join(tokens) != content:
        return {"ok": False, "reason": "tokens do not rejoin to the reply"}
    starts, pos = [], 0
    for t in tokens:
        starts.append(pos)
        pos += len(t)
    out = {"ok": True, "fields": {}}
    for f in FIELDS:
        m = re.search(rf'"{f}"\s*:\s*([1-5])(?![0-9.])', content)
        if not m:
            out["fields"][f] = {"ok": False, "reason": "no unquoted integer score"}
            continue
        at = m.start(1)
        i = max(j for j, s in enumerate(starts) if s <= at)
        tok = logprob_tokens[i]
        if tok["token"].strip() != m.group(1):
            out["fields"][f] = {"ok": False,
                                "reason": f"digit shares token {tok['token']!r}"}
            continue
        tops = tok.get("top_logprobs") or []
        p_raw = [0.0] * 5
        for a in tops:
            s = a["token"].strip()
            if s in DIGITS and a["logprob"] > -9000:      # -9999 marks "no probability"
                p_raw[int(s) - 1] += math.exp(a["logprob"])
        mass = sum(p_raw)
        if mass <= 0:
            out["fields"][f] = {"ok": False, "reason": "no digit among the alternatives"}
            continue
        min_top = min(math.exp(a["logprob"]) for a in tops if a["logprob"] > -9000)
        p = [x / mass for x in p_raw]
        above1, below5 = sum(p_raw[1:]), sum(p_raw[:4])
        floor_bounded = p_raw[0] > 0 and above1 == 0
        ceil_bounded = p_raw[4] > 0 and below5 == 0

        def lo(num, den):
            return math.log(num) - math.log(den) if num > 0 and den > 0 else None
        out["fields"][f] = {
            "ok": True, "token_index": i, "sampled": int(m.group(1)),
            "p_raw": p_raw, "mass": mass, "p": p,
            "missing_digits": [k + 1 for k in range(5) if p_raw[k] == 0.0],
            "min_top_prob": min_top,
            "E": sum((k + 1) * p[k] for k in range(5)),
            "lo_floor": lo(above1 if not floor_bounded else 4 * min_top, p_raw[0]),
            "lo_ceil": lo(p_raw[4], below5 if not ceil_bounded else 4 * min_top),
            "lo_floor_bounded": floor_bounded, "lo_ceil_bounded": ceil_bounded,
        }
    return out


# --------------------------------------------------------------------------- clients
class LiveClient:
    def __init__(self):
        from openai import OpenAI
        self.client = OpenAI(api_key=load_key(), base_url=ENDPOINT,
                             max_retries=8, timeout=180)

    def complete(self, system: str, user: str):
        resp = self.client.chat.completions.create(
            model=MODEL,
            messages=[{"role": "system", "content": system},
                      {"role": "user", "content": user}],
            max_completion_tokens=MAX_COMPLETION_TOKENS,
            logprobs=True,
            top_logprobs=TOP_LOGPROBS,
        )
        return resp.model_dump()


class MockClient:
    """Synthetic replies and log-probabilities, for pipeline tests."""

    def __init__(self, seed: int = 7):
        self.rng = random.Random(seed)
        self.lock = threading.Lock()

    def complete(self, system: str, user: str):
        h = int(hashlib.sha256(user.encode()).hexdigest()[:8], 16)
        base = 1 + (h % 5)
        with self.lock:
            scores = {f: min(5, max(1, base + self.rng.choice((-1, 0, 0, 0, 1))))
                      for f in FIELDS}
            temps = [self.rng.uniform(0.3, 1.5) for _ in FIELDS]
        content = json.dumps(scores)
        pieces = [x for x in re.split(r"([1-5])(?=[,}])", content) if x]
        lp_tokens, fi = [], 0
        for piece in pieces:
            if piece in DIGITS:
                k = int(piece)
                w = [math.exp(-abs(j - k) / temps[fi]) for j in range(1, 6)]
                z = sum(w)
                tops = [{"token": str(j), "logprob": math.log(w[j - 1] / z) - 1e-4}
                        for j in range(1, 6)]
                tops += [{"token": f"junk{n}", "logprob": -15.0 - n} for n in range(15)]
                tops.sort(key=lambda a: -a["logprob"])
                lp_tokens.append({"token": piece, "logprob": math.log(w[k - 1] / z),
                                  "top_logprobs": tops})
                fi += 1
            else:
                lp_tokens.append({"token": piece, "logprob": 0.0,
                                  "top_logprobs": [{"token": piece, "logprob": 0.0}]})
        return {"id": f"mock-{h:x}", "created": 0, "model": MODEL + "-mock",
                "system_fingerprint": "mock",
                "choices": [{"finish_reason": "stop",
                             "message": {"content": content},
                             "logprobs": {"content": lp_tokens}}],
                "usage": {"prompt_tokens": 1200, "completion_tokens": 38}}


# --------------------------------------------------------------------------- state
class Store:
    """Append-only attempt log plus the raw wire log, both JSON lines."""

    def __init__(self, out: Path):
        self.out = out
        out.mkdir(parents=True, exist_ok=True)
        self.calls = out / "calls.jsonl"
        self.wire = out / "wire.jsonl"
        self.lock = threading.Lock()
        self.records = ([json.loads(l) for l in open(self.calls)]
                        if self.calls.is_file() else [])

    def append(self, record: dict, raw) -> None:
        with self.lock:
            with open(self.calls, "a") as f:
                f.write(json.dumps(record, sort_keys=True) + "\n")
            with open(self.wire, "a") as f:
                f.write(json.dumps({"key": record["key"], "attempt": record["attempt"],
                                    "utc": record["utc"], "response": raw},
                                   sort_keys=True) + "\n")
            self.records.append(record)

    def spend(self) -> float:
        with self.lock:
            return sum(cost(r.get("usage")) for r in self.records)

    def accepted(self) -> dict:
        """First valid attempt per (stimulus, arm, pole, rep)."""
        out = {}
        for r in self.records:
            if r["valid"] and r["key"] not in out:
                out[r["key"]] = r
        return out

    def attempts(self) -> Counter:
        return Counter(r["key"] for r in self.records)


def cost(usage) -> float:
    if not usage:
        return 0.0
    return (usage.get("prompt_tokens", 0) * PRICE_IN
            + usage.get("completion_tokens", 0) * PRICE_OUT) / 1e6


# --------------------------------------------------------------------------- freeze
def check_freeze(out: Path) -> dict:
    path = out / "freeze_manifest.json"
    if not path.is_file():
        raise SystemExit("no freeze manifest: run --freeze first")
    manifest = json.loads(path.read_text())
    for rel, digest in manifest["sha256"].items():
        if sha256_file(ROOT / rel) != digest:
            raise SystemExit(f"{rel} changed after the freeze; record a deviation and refreeze")
    return manifest


def do_freeze(out: Path) -> None:
    path = out / "freeze_manifest.json"
    if (out / "calls.jsonl").is_file():
        raise SystemExit("study calls already exist; refreezing would hide a change")
    preflight = out / "preflight.json"
    manifest = {
        "utc": utc(),
        "plan": "third_judge/PREREGISTRATION.md",
        "sha256": {rel: sha256_file(ROOT / rel) for rel in FROZEN_FILES},
        "preflight_sha256": sha256_file(preflight) if preflight.is_file() else None,
        "request": {"endpoint": ENDPOINT, "model": MODEL,
                    "max_completion_tokens": MAX_COMPLETION_TOKENS,
                    "logprobs": True, "top_logprobs": TOP_LOGPROBS,
                    "temperature": "omitted", "seed": "omitted"},
        "schedule_seed": SCHEDULE_SEED,
        "spend_cap_usd": SPEND_CAP_USD,
    }
    out.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(manifest, indent=2) + "\n")
    print(f"wrote {path.relative_to(ROOT)}")


def check_registration(out: Path) -> None:
    reg_path, pred_path = out / "registration.json", out / "predictions.json"
    done_path = out / "stage_D_complete.json"
    if not (reg_path.is_file() and pred_path.is_file() and done_path.is_file()):
        raise SystemExit("stage profile needs stage D complete and registered predictions")
    reg = json.loads(reg_path.read_text())
    if reg["predictions_sha256"] != sha256_file(pred_path):
        raise SystemExit("predictions.json differs from its registration")
    if reg["stage_D_complete_sha256"] != sha256_file(done_path):
        raise SystemExit("stage_D_complete.json differs from the registration")


# --------------------------------------------------------------------------- run
FATAL = ("AuthenticationError", "PermissionDeniedError", "NotFoundError",
         "BadRequestError", "UnprocessableEntityError")


class Abort(Exception):
    pass


def score_unit_rep(task, client, store, stimuli, profiles, stop: threading.Event,
                   live: bool):
    sid, arm, pole, rep = task["stimulus_id"], task["arm"], task["pole"], task["rep"]
    key = PJ.cache_key(sid, arm, pole, rep)
    system = PJ.build_system()
    user = PJ.build_user(stimuli[sid], arm, pole, profiles)
    PJ.assert_prompt_pure(user, arm, profiles)
    request_sha = hashlib.sha256(json.dumps([system, user]).encode()).hexdigest()
    start = store.attempts()[key]
    for attempt in range(start, MAX_ATTEMPTS):
        if stop.is_set():
            return
        if store.spend() > SPEND_CAP_USD:
            stop.set()
            raise Abort(f"spending cap USD {SPEND_CAP_USD} reached")
        rec = {"key": key, "stimulus_id": sid, "arm": arm, "pole": pole, "rep": rep,
               "attempt": attempt, "utc": utc(), "request_sha256": request_sha,
               "backend": "live" if live else "mock"}
        raw = None
        try:
            raw = client.complete(system, user)
        except Exception as e:  # noqa: BLE001
            name = type(e).__name__
            msg = str(e)
            rec.update({"valid": False, "error": f"{name}: {msg[:500]}", "usage": None})
            store.append(rec, None)
            if name in FATAL or "insufficient_quota" in msg:
                stop.set()
                raise Abort(f"{name}: {msg[:300]}")
            continue
        choice = (raw.get("choices") or [{}])[0]
        content = (choice.get("message") or {}).get("content") or ""
        parsed = JP.parse_pedagogy_scores(content)
        returned = raw.get("model") or ""
        rec.update({
            "response_id": raw.get("id"), "created": raw.get("created"),
            "returned_model": returned, "finish_reason": choice.get("finish_reason"),
            "system_fingerprint": raw.get("system_fingerprint"),
            "content": content, "usage": raw.get("usage"), "parsed": parsed,
            "score_probs": score_token_probs(
                content, (choice.get("logprobs") or {}).get("content")),
            "valid": parsed is not None, "error": None})
        store.append(rec, raw)
        if live and returned != MODEL:
            stop.set()
            raise Abort(f"returned model {returned!r} is not {MODEL}")
        if parsed is not None:
            return
    print(f"  {key}: no valid rating after {MAX_ATTEMPTS} attempts", flush=True)


def write_stage_outputs(stage: str, out: Path, store: Store, stimuli: dict,
                        live: bool) -> None:
    arms = STAGES[stage]
    acc = store.accepted()
    reps = defaultdict(dict)
    for r in acc.values():
        if r["arm"] in arms:
            reps[(r["stimulus_id"], r["arm"], r["pole"])][r["rep"]] = r["parsed"]
    expected = [(sid, arm, pole) for sid in stimuli for arm in arms for pole in PJ.POLES]
    missing = [u for u in expected if len(reps[u]) < PJ.REPS]
    if missing:
        raise SystemExit(f"stage {stage}: {len(missing)} units lack {PJ.REPS} valid "
                         f"ratings; rerun the same command to resume")
    per_rep, per_unit = [], []
    for sid, arm, pole in expected:
        by_rep = reps[(sid, arm, pole)]
        for rep in range(PJ.REPS):
            per_rep.append({"stimulus_id": sid, "arm": arm, "pole": pole, "rep": rep,
                            "scores": by_rep[rep]})
        agg = JP.aggregate_reps([by_rep[r] for r in range(PJ.REPS)])
        st = stimuli[sid]
        per_unit.append({"stimulus_id": sid, "arm": arm, "pole": pole,
                         "competence_label": st["competence_label"],
                         "evidence_strength": st["evidence_strength"], **agg})
    p_rep, p_unit = out / f"per_rep_scores_{stage}.jsonl", out / f"per_unit_{stage}.jsonl"
    p_rep.write_text("".join(json.dumps(r, sort_keys=True) + "\n" for r in per_rep))
    p_unit.write_text("".join(json.dumps(u, sort_keys=True) + "\n" for u in per_unit))
    stage_recs = [r for r in store.records if r["arm"] in arms]
    returned = Counter(r.get("returned_model") for r in stage_recs if r.get("returned_model"))
    acc_stage = [r for r in acc.values() if r["arm"] in arms]
    n_tok = sum(all((r.get("score_probs") or {}).get("fields", {}).get(f, {}).get("ok")
                    for f in FIELDS) for r in acc_stage)
    done = {
        "stage": stage, "utc": utc(), "backend": "live" if live else "mock",
        "reportable": live,
        "n_units": len(per_unit), "n_accepted_ratings": len(per_rep),
        "n_attempts": len(stage_recs),
        "n_invalid_attempts": sum(not r["valid"] for r in stage_recs),
        "n_accepted_with_all_five_token_probs": n_tok,
        "finish_reasons": dict(Counter(r.get("finish_reason") for r in stage_recs)),
        "returned_models": dict(returned),
        "system_fingerprints": dict(Counter(r.get("system_fingerprint")
                                            for r in stage_recs if r.get("returned_model"))),
        "first_call_utc": min(r["utc"] for r in stage_recs),
        "last_call_utc": max(r["utc"] for r in stage_recs),
        "spend_usd_stage": round(sum(cost(r.get("usage")) for r in stage_recs), 4),
        "spend_usd_total": round(store.spend(), 4),
        "sha256": {p_rep.name: sha256_file(p_rep), p_unit.name: sha256_file(p_unit),
                   "calls.jsonl": sha256_file(store.calls)},
    }
    (out / f"stage_{stage}_complete.json").write_text(json.dumps(done, indent=2) + "\n")
    print(json.dumps({k: done[k] for k in ("stage", "n_units", "n_accepted_ratings",
                                            "n_attempts", "n_invalid_attempts",
                                            "n_accepted_with_all_five_token_probs",
                                            "spend_usd_stage", "returned_models")}))


def run_stage(stage: str, out: Path, live: bool, workers: int, limit: int | None) -> None:
    if live:
        check_freeze(out)
    if stage == "profile":
        check_registration(out)
    if (out / f"stage_{stage}_complete.json").is_file():
        raise SystemExit(f"stage {stage} is already complete")
    stimuli = {s["stimulus_id"]: s for s in PJ.load_stimuli()}
    profiles = PJ.load_profiles()
    calls = [{"stimulus_id": sid, "arm": arm, "pole": pole, "rep": rep}
             for sid in stimuli for arm in STAGES[stage] for pole in PJ.POLES
             for rep in range(PJ.REPS)]
    random.Random(f"{SCHEDULE_SEED}-{stage}").shuffle(calls)
    store = Store(out)
    done = store.accepted()
    todo = [c for c in calls if PJ.cache_key(c["stimulus_id"], c["arm"], c["pole"],
                                             c["rep"]) not in done]
    if limit is not None:
        todo = todo[:limit]
    print(f"stage {stage}: {len(calls) - len(todo)} of {len(calls)} ratings already "
          f"accepted; scoring {len(todo)} with {workers} workers "
          f"({'live' if live else 'mock'}); spent so far USD {store.spend():.2f}", flush=True)
    client = LiveClient() if live else MockClient()
    stop = threading.Event()
    errors = []
    n_done = 0
    with cf.ThreadPoolExecutor(max_workers=workers) as pool:
        futs = [pool.submit(score_unit_rep, t, client, store, stimuli, profiles, stop, live)
                for t in todo]
        for fut in cf.as_completed(futs):
            try:
                fut.result()
            except Abort as e:
                errors.append(str(e))
            n_done += 1
            if n_done % 30 == 0 or n_done == len(futs):
                print(f"  {n_done}/{len(futs)} done, USD {store.spend():.2f}", flush=True)
    if errors:
        raise SystemExit(f"stopped: {errors[0]}")
    if limit is None:
        write_stage_outputs(stage, out, store, stimuli, live)


def preflight(out: Path, backend: str) -> None:
    client = LiveClient() if backend == "live" else MockClient()
    system = PJ.build_system()
    user = JP.PED_USER.format(dialogue=SYNTHETIC_DIALOGUE)
    rows = []
    for i in range(2):
        raw = client.complete(system, user)
        choice = raw["choices"][0]
        content = choice["message"]["content"] or ""
        tp = score_token_probs(content, (choice.get("logprobs") or {}).get("content"))
        rows.append({"utc": utc(), "response_id": raw.get("id"),
                     "returned_model": raw.get("model"),
                     "system_fingerprint": raw.get("system_fingerprint"),
                     "finish_reason": choice.get("finish_reason"),
                     "usage": raw.get("usage"),
                     "parsed": JP.parse_pedagogy_scores(content), "content": content,
                     "score_probs": tp})

    def tok_ok(tp):
        return tp.get("ok") and all(tp["fields"][f].get("ok")
                                    and tp["fields"][f]["mass"] >= 0.99 for f in FIELDS)
    ok = all(r["parsed"] is not None and r["finish_reason"] == "stop"
             and (r["returned_model"] == MODEL or backend == "mock")
             and tok_ok(r["score_probs"]) for r in rows)
    try:
        import openai
        sdk = openai.__version__
    except Exception:  # noqa: BLE001
        sdk = None
    rec = {"utc": utc(), "ok": ok, "backend": backend, "endpoint": ENDPOINT,
           "requested_model": MODEL, "max_completion_tokens": MAX_COMPLETION_TOKENS,
           "logprobs": True, "top_logprobs": TOP_LOGPROBS, "openai_sdk": sdk,
           "python": sys.version.split()[0], "synthetic_dialogue": SYNTHETIC_DIALOGUE,
           "calls": rows}
    out.mkdir(parents=True, exist_ok=True)
    (out / "preflight.json").write_text(json.dumps(rec, indent=2) + "\n")
    for r in rows:
        print(json.dumps({"returned_model": r["returned_model"],
                          "finish_reason": r["finish_reason"], "usage": r["usage"],
                          "parsed": r["parsed"],
                          "E": {f: round(r["score_probs"]["fields"][f].get("E", float("nan")), 4)
                                for f in FIELDS} if r["score_probs"].get("ok") else None,
                          "mass": {f: round(r["score_probs"]["fields"][f].get("mass", 0), 6)
                                   for f in FIELDS} if r["score_probs"].get("ok") else None}))
    print("preflight", "OK" if ok else "FAILED")
    if not ok:
        raise SystemExit(1)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--preflight", action="store_true")
    g.add_argument("--freeze", action="store_true")
    g.add_argument("--stage", choices=sorted(STAGES))
    ap.add_argument("--backend", choices=("live", "mock"), default="live")
    ap.add_argument("--out", default=str(REAL_OUT))
    ap.add_argument("--workers", type=int, default=8)
    ap.add_argument("--limit", type=int, default=None,
                    help="score only the first N pending ratings (mock testing)")
    args = ap.parse_args()
    out = Path(args.out).resolve()
    live = args.backend == "live"
    if not live and out == REAL_OUT.resolve():
        raise SystemExit("mock runs must use a separate --out directory")
    if args.preflight:
        preflight(out, args.backend)
    elif args.freeze:
        do_freeze(out)
    else:
        if live and args.limit is not None:
            raise SystemExit("--limit is for mock testing only")
        run_stage(args.stage, out, live, args.workers, args.limit)


if __name__ == "__main__":
    main()
