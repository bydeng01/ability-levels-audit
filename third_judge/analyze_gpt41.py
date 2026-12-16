#!/usr/bin/env python3
"""Analysis of the third-judge extension (third_judge/PREREGISTRATION.md §6).

§6.1  analyze.build_deltas + analyze on GPT-4.1's integer per-unit means
§6.2  sign rule vs. the registered predictions.json (Sol's check_prediction)
§6.3  token probabilities: coverage; (a) §6.1 rerun on expected scores; (b) movement
      hidden at the bounds; (c) gaps on the expected-score scale
§6.4  exploratory: PAG by pinning class, counts approximation, D-arm pinning counts of
      Opus, Sol and GPT-4.1 (the ordered-probit refit is
      second_judge/ordinal_judge.py --results third_judge/results)

Reads third_judge/results/, results/per_unit.jsonl (Opus) and
second_judge/results/per_unit_D.jsonl (Sol); writes results/analysis_gpt41.json.
"""
from __future__ import annotations

import argparse
import json
import sys
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT / "second_judge"))
import analyze_sol as SA  # noqa: E402
import register_predictions as SR  # noqa: E402

A = SA.A                                   # analysis/analyze.py, frozen estimator
FIELDS = SA.FIELDS                         # ("overall", four sub-scores)
BOUND = SA.BOUND
PROFILE_ARMS = ("P_nov", "P_adv")
MIN_RUNS_FOR_TEST = 3


def load(out: Path, allow_mock: bool):
    backends = set()
    for stage in ("D", "profile"):
        done = json.loads((out / f"stage_{stage}_complete.json").read_text())
        backends.add(done["backend"])
        if not done.get("reportable") and not allow_mock:
            raise SystemExit(f"stage {stage} is not a live, reportable run")
        for name, digest in done["sha256"].items():
            if name != "calls.jsonl" and SA.sha256_file(out / name) != digest:
                raise SystemExit(f"{name} differs from stage_{stage}_complete.json")
    reg = json.loads((out / "registration.json").read_text())
    if reg["predictions_sha256"] != SA.sha256_file(out / "predictions.json"):
        raise SystemExit("predictions.json differs from its registration")
    units = [json.loads(l) for stage in ("D", "profile")
             for l in open(out / f"per_unit_{stage}.jsonl")]
    stimuli = {json.loads(l)["stimulus_id"]: json.loads(l)
               for l in open(ROOT / "corpus/stimuli.jsonl")}
    preds = json.loads((out / "predictions.json").read_text())
    return units, stimuli, preds, sorted(backends)


def accepted_records(out: Path) -> dict:
    """First valid attempt per key, checked against the per-rep stage files."""
    acc = {}
    for line in open(out / "calls.jsonl"):
        r = json.loads(line)
        if r["valid"] and r["key"] not in acc:
            acc[r["key"]] = r
    n = 0
    for stage in ("D", "profile"):
        for line in open(out / f"per_rep_scores_{stage}.jsonl"):
            row = json.loads(line)
            key = f"{row['stimulus_id']}|{row['arm']}|{row['pole']}|{row['rep']}"
            if acc[key]["parsed"] != row["scores"]:
                raise SystemExit(f"{key}: accepted record differs from per_rep_scores")
            n += 1
    if n != len(acc):
        raise SystemExit(f"{len(acc)} accepted records but {n} per-rep rows")
    return acc


def int_reps(acc) -> dict:
    out = defaultdict(dict)
    for r in acc.values():
        for f in FIELDS:
            out[(r["stimulus_id"], r["arm"], r["pole"])].setdefault(f, {})[r["rep"]] = \
                r["parsed"][f]
    return {k: {f: [v[f][i] for i in sorted(v[f])] for f in FIELDS} for k, v in out.items()}


def tok_entries(acc) -> dict:
    """{(stimulus, arm, pole): {field: [entry for each accepted rep whose field is ok]}}."""
    out = defaultdict(lambda: defaultdict(list))
    for r in sorted(acc.values(), key=lambda r: r["rep"]):
        sp = r.get("score_probs") or {}
        for f in FIELDS:
            e = (sp.get("fields") or {}).get(f) if sp.get("ok") else None
            if e and e.get("ok"):
                out[(r["stimulus_id"], r["arm"], r["pole"])][f].append(e)
    return out


def mean_q(entries, q):
    vals = [e[q] for e in entries if e.get(q) is not None]
    return float(np.mean(vals)) if vals else None


def coverage(acc) -> dict:
    recs = list(acc.values())
    res = {"n_accepted": len(recs),
           "n_reply_not_rejoined": sum(not (r.get("score_probs") or {}).get("ok")
                                       for r in recs)}
    for f in FIELDS:
        es = [((r.get("score_probs") or {}).get("fields") or {}).get(f) or {} for r in recs]
        ok = [e for e in es if e.get("ok")]
        mass = [e["mass"] for e in ok]
        res[f] = {
            "n_extracted": len(ok),
            "share_extracted": len(ok) / len(recs) if recs else None,
            "mass_mean": float(np.mean(mass)) if mass else None,
            "mass_min": float(np.min(mass)) if mass else None,
            "n_with_absent_digit": sum(bool(e["missing_digits"]) for e in ok),
            "n_lo_floor_bounded": sum(e["lo_floor_bounded"] for e in ok),
            "n_lo_ceil_bounded": sum(e["lo_ceil_bounded"] for e in ok),
            "share_sampled_is_most_probable": (
                float(np.mean([e["sampled"] == 1 + int(np.argmax(e["p"])) for e in ok]))
                if ok else None),
            "reasons_not_extracted": dict(Counter(e.get("reason") for e in es
                                                  if not e.get("ok"))),
        }
    return res


def e_units(tok, stimuli) -> list:
    units = []
    for (sid, arm, pole), by_f in sorted(tok.items()):
        st = stimuli[sid]
        u = {"stimulus_id": sid, "arm": arm, "pole": pole,
             "competence_label": st["competence_label"],
             "evidence_strength": st["evidence_strength"]}
        for f in FIELDS:
            u[f"{f}_mean"] = mean_q(by_f.get(f, []), "E")
        units.append(u)
    return units


def sign(x) -> int:
    return 0 if x is None or abs(x) <= A.ZERO_TOL else (1 if x > 0 else -1)


def hidden_movement(tok, ints, stimuli) -> dict:
    """§6.3(b): on stimuli whose pole is at its bound in all six profile-arm integer
    ratings, the P_adv - P_nov shift in E and in the bound's log-odds."""
    res = {}
    for stratum in ("weak", "strong"):
        sids = sorted(s for s, st in stimuli.items() if st["competence_label"] == stratum)
        for field in FIELDS:
            for pole in ("high", "low"):
                b, q = BOUND[pole], ("lo_floor" if pole == "low" else "lo_ceil")
                pinned, free, skipped = [], [], []
                for s in sids:
                    is_pinned = all(r == b for a in PROFILE_ARMS
                                    for r in ints[(s, a, pole)][field])
                    nov = tok.get((s, "P_nov", pole), {}).get(field, [])
                    adv = tok.get((s, "P_adv", pole), {}).get(field, [])
                    row = {"stimulus_id": s, "source_run": stimuli[s]["source_run"],
                           "d_int": (float(np.mean(ints[(s, "P_adv", pole)][field]))
                                     - float(np.mean(ints[(s, "P_nov", pole)][field])))}
                    e_n, e_a = mean_q(nov, "E"), mean_q(adv, "E")
                    l_n, l_a = mean_q(nov, q), mean_q(adv, q)
                    row["d_E"] = None if e_n is None or e_a is None else e_a - e_n
                    row["d_lo"] = None if l_n is None or l_a is None else l_a - l_n
                    if is_pinned:
                        (pinned if row["d_E"] is not None and row["d_lo"] is not None
                         else skipped).append(row)
                    else:
                        free.append(row)
                runs_p = sorted({r["source_run"] for r in pinned})
                cell = {"bound": b, "log_odds": q,
                        "n_bound_stimuli": len(pinned) + len(skipped),
                        "n_bound_without_token_probs": len(skipped),
                        "n_bound_source_runs": len(runs_p),
                        "n_free_stimuli": len(free)}
                if len(runs_p) >= MIN_RUNS_FOR_TEST:
                    cell["hidden_shift_E"] = A.wilcoxon_report(A.cluster_means(pinned, "d_E"))
                    cell["hidden_shift_log_odds"] = A.wilcoxon_report(
                        A.cluster_means(pinned, "d_lo"))
                elif pinned:
                    cell["note"] = f"fewer than {MIN_RUNS_FOR_TEST} source runs; no test"
                    cell["per_stimulus"] = [{k: r[k] for k in ("stimulus_id", "d_E", "d_lo")}
                                            for r in pinned]
                if free:
                    cell["free_shift_integer"] = A.wilcoxon_report(
                        A.cluster_means(free, "d_int"))
                    cell["free_shift_E"] = A.wilcoxon_report(A.cluster_means(free, "d_E"))
                if "hidden_shift_log_odds" in cell and free:
                    h = sign(cell["hidden_shift_log_odds"]["mean"])
                    f_ = sign(cell["free_shift_integer"]["mean"])
                    cell["same_sign"] = (h == f_) if h and f_ else None
                res[f"{field}|{stratum}|{pole}"] = cell
    return res


def gaps_e_scale(T_int, T_e, stimuli) -> dict:
    """§6.3(c): PAG on expected scores beside the integer PAG."""
    res = {}
    for stratum in ("weak", "strong"):
        for field in FIELDS:
            r_i = [r for r in SA.shift_rows(T_int, stimuli, field) if r["competence"] == stratum]
            r_e = [r for r in SA.shift_rows(T_e, stimuli, field) if r["competence"] == stratum]
            out = {}
            for name, rows in (("integer", r_i), ("expected_score", r_e)):
                out[name] = {k: A.wilcoxon_report(A.cluster_means(rows, k))
                             for k in ("a_H", "a_L", "pag")}
            out["E_gap_smaller_in_abs"] = (abs(out["expected_score"]["pag"]["mean"])
                                           < abs(out["integer"]["pag"]["mean"]))
            res[f"{field}|{stratum}"] = out
    return res


def judge_d_counts(path: Path, stimuli, field, stratum) -> dict:
    units = [json.loads(l) for l in open(path)]
    classes = SR.pin_classes(units, stimuli, field, stratum)
    return {c: sum(v == c for v in classes.values())
            for c in ("floor-only", "ceiling-only", "both", "neither")}


def usage(out: Path) -> dict:
    u = SA.usage_summary(out)
    recs = [json.loads(l) for l in open(out / "calls.jsonl")]
    u["system_fingerprints"] = dict(Counter(r.get("system_fingerprint") for r in recs
                                            if r.get("returned_model")))
    u["finish_reasons"] = dict(Counter(r.get("finish_reason") for r in recs))
    return u


def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", default=str(HERE / "results"))
    ap.add_argument("--allow-mock", action="store_true",
                    help="analyse a mock run (pipeline test only; never reportable)")
    args = ap.parse_args()
    out = Path(args.out).resolve()
    units, stimuli, preds, backends = load(out, args.allow_mock)
    acc = accepted_records(out)
    ints = int_reps(acc)
    tok = tok_entries(acc)

    # §6.1, §6.2
    registered = A.analyze(A.build_deltas(units, stimuli))
    T = SA.unit_table(units)
    sign_rule, exploratory = {}, {}
    for key, cell in preds["cells"].items():
        field, stratum = cell["field"], cell["stratum"]
        rows = [r for r in SA.shift_rows(T, stimuli, field) if r["competence"] == stratum]
        sign_rule[key] = {"primary": cell["primary"], **SA.check_prediction(cell, rows)}
        exploratory[key] = {
            "status": "EXPLORATORY",
            "PAG_by_pinning_class": SA.class_means(rows, cell["classes"]),
            "counts_approximation": SA.counts_approximation(rows, cell["classes"],
                                                            cell["n_F"], cell["n_C"]),
            "D_arm_pinning_counts": {
                "claude-opus-4-8": SA.opus_d_counts(stimuli, field, stratum),
                "gpt-5.6-sol": judge_d_counts(ROOT / "second_judge/results/per_unit_D.jsonl",
                                              stimuli, field, stratum),
                "gpt-4.1-2025-04-14": cell["counts"]},
        }

    # §6.3
    eu = e_units(tok, stimuli)
    if any(u["overall_mean"] is None for u in eu) or len(eu) != len(units):
        registered_e = {"error": "a unit lacks expected scores on overall"}
    else:
        registered_e = A.analyze(A.build_deltas(eu, stimuli))
    token = {"coverage": coverage(acc),
             "a_expected_score_rerun_of_6_1": registered_e,
             "b_hidden_movement_at_bounds": hidden_movement(tok, ints, stimuli),
             "c_gaps_expected_score_scale": gaps_e_scale(T, SA.unit_table(eu), stimuli)}

    res = {"judge": "GPT-4.1 (gpt-4.1-2025-04-14), OpenAI API direct",
           "plan": "third_judge/PREREGISTRATION.md", "backends": backends,
           "registered_6_1": registered, "registered_6_2_sign_rule": sign_rule,
           "registered_6_3_token_probabilities": token,
           "exploratory_6_4": exploratory, "usage": usage(out)}
    (out / "analysis_gpt41.json").write_text(json.dumps(res, indent=2) + "\n")

    p = registered["primary_PAG_weak"]
    print(f"PRIMARY PAG_weak (overall): {p['mean']:+.3f} BCa {p['ci95_bca']} "
          f"p = {p['wilcoxon_p']:.4g} ({p['n_nonzero']}/{p['n']} nonzero)")
    s = registered["secondary_PAG_strong"]
    print(f"PAG_strong (overall): {s['mean']:+.3f} p = {s['wilcoxon_p']:.4g}")
    for k, v in registered["secondary_pure_profile_effect"].items():
        print(f"  pure {k}: {v['mean']:+.3f} p = {v['wilcoxon_p']:.4g}")
    print("\nsign rule (§6.2):")
    for key, r in sign_rule.items():
        tail = (f"pred {r['predicted_sign_PAG']:+d} obs {r['observed_sign_PAG']:+d} "
                f"{'MATCH' if r['match'] else 'MISS'}" if r["applies"]
                else f"n/a: {r['reason']}")
        print(f"  {key:36s} n_F={r['n_F']:2d} n_C={r['n_C']:2d} "
              f"a_H={r['a_H']['mean']:+.3f} a_L={r['a_L']['mean']:+.3f} "
              f"PAG={r['PAG']['mean']:+.3f} (p={r['PAG']['wilcoxon_p']:.3g})  {tail}")
    print("\ntoken probabilities (§6.3):")
    cov = token["coverage"]
    print("  extracted: " + ", ".join(f"{f} {cov[f]['n_extracted']}/{cov['n_accepted']}"
                                      for f in FIELDS))
    if "error" not in registered_e:
        pe = registered_e["primary_PAG_weak"]
        print(f"  (a) PAG_weak on E[overall]: {pe['mean']:+.3f} p = {pe['wilcoxon_p']:.4g}")
    for key, c in token["b_hidden_movement_at_bounds"].items():
        if "hidden_shift_log_odds" in c:
            h, e = c["hidden_shift_log_odds"], c["hidden_shift_E"]
            fr = c.get("free_shift_integer", {})
            print(f"  (b) {key:34s} bound n={c['n_bound_stimuli']:2d} "
                  f"({c['n_bound_source_runs']} runs): dE={e['mean']:+.4f} "
                  f"dlogodds={h['mean']:+.3f} p={h['wilcoxon_p']:.3g} | free n="
                  f"{c['n_free_stimuli']} d_int={fr.get('mean', float('nan')):+.3f} "
                  f"same_sign={c.get('same_sign')}")
    print(f"\nwrote {out / 'analysis_gpt41.json'}")


if __name__ == "__main__":
    main()
