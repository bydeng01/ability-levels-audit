#!/usr/bin/env python3
"""Analysis of the second-judge extension (second_judge/PREREGISTRATION.md §6).

§6.1  analyze.build_deltas + analyze on Sol's per-unit means
§6.2  sign rule vs. registered predictions.json
§6.3  exploratory: PAG by pinning class, counts approximation, Opus vs Sol D-arm pinning

Reads second_judge/results/ and results/per_unit.jsonl (Opus);
writes second_judge/results/analysis_sol.json.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import statistics
import sys
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT / "analysis"))
import analyze as A  # noqa: E402  frozen estimator

FIELDS = ("overall",) + tuple(A.SUB_FIELDS)
BOUND = {"high": 5.0, "low": 1.0}
EPS = 1e-9


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def load(out: Path):
    for stage in ("D", "profile"):
        done = json.loads((out / f"stage_{stage}_complete.json").read_text())
        if not done.get("reportable"):
            raise SystemExit(f"stage {stage} is not a live, reportable run")
        for name, digest in done["sha256"].items():
            if name != "calls.jsonl" and sha256_file(out / name) != digest:
                raise SystemExit(f"{name} differs from stage_{stage}_complete.json")
    reg = json.loads((out / "registration.json").read_text())
    if reg["predictions_sha256"] != sha256_file(out / "predictions.json"):
        raise SystemExit("predictions.json differs from its registration")
    units = [json.loads(l) for stage in ("D", "profile")
             for l in open(out / f"per_unit_{stage}.jsonl")]
    stimuli = {json.loads(l)["stimulus_id"]: json.loads(l)
               for l in open(ROOT / "corpus/stimuli.jsonl")}
    preds = json.loads((out / "predictions.json").read_text())
    return units, stimuli, preds


def unit_table(units):
    T = defaultdict(dict)
    for u in units:
        T[u["stimulus_id"]][(u["arm"], u["pole"])] = u
    return T


def shift_rows(T, stimuli, field):
    """Per stimulus, one field: a_H, a_L (S(R_j|P_adv) - S(R_j|P_nov)) and PAG = a_L - a_H."""
    rows = []
    for sid, cells in sorted(T.items()):
        st = stimuli[sid]
        v = {k: cells[k].get(f"{field}_mean") for k in cells}
        if any(v[(a, p)] is None for a in ("P_nov", "P_adv") for p in ("high", "low")):
            continue
        a_h = v[("P_adv", "high")] - v[("P_nov", "high")]
        a_l = v[("P_adv", "low")] - v[("P_nov", "low")]
        rows.append({"stimulus_id": sid, "source_run": st["source_run"],
                     "competence": st["competence_label"], "a_H": a_h, "a_L": a_l,
                     "pag": a_l - a_h,
                     "D_high": v.get(("D", "high")), "D_low": v.get(("D", "low"))})
    return rows


def sign(x: float) -> int:
    return 0 if abs(x) <= A.ZERO_TOL else (1 if x > 0 else -1)


def check_prediction(cell, rows):
    a_h = A.wilcoxon_report(A.cluster_means(rows, "a_H"))
    a_l = A.wilcoxon_report(A.cluster_means(rows, "a_L"))
    pag = A.wilcoxon_report(A.cluster_means(rows, "pag"))
    n_f, n_c = cell["n_F"], cell["n_C"]
    s_h, s_l = sign(a_h["mean"]), sign(a_l["mean"])
    res = {"n_F": n_f, "n_C": n_c, "counts": cell["counts"],
           "a_H": a_h, "a_L": a_l, "PAG": pag}
    if n_c == n_f:
        res.update({"applies": False, "reason": "n_C equals n_F"})
    elif s_h == 0 or s_l == 0 or s_h != s_l:
        res.update({"applies": False,
                    "reason": "no common-shift pattern (a_H and a_L differ in sign "
                              "or one is zero)"})
    else:
        s = s_h
        predicted = s * (1 if n_c > n_f else -1)
        smaller_pred = "high" if n_c > n_f else "low"
        smaller_obs = "high" if abs(a_h["mean"]) < abs(a_l["mean"]) else "low"
        res.update({"applies": True, "s": s, "predicted_sign_PAG": predicted,
                    "observed_sign_PAG": sign(pag["mean"]),
                    "predicted_smaller_shift_pole": smaller_pred,
                    "observed_smaller_shift_pole": smaller_obs,
                    "match": sign(pag["mean"]) == predicted})
    return res


def class_means(rows, classes):
    by = defaultdict(list)
    for r in rows:
        by[classes[r["stimulus_id"]]].append(r["pag"])
    return {c: {"n": len(v), "mean_PAG": float(np.mean(v)) if v else None}
            for c, v in sorted(by.items())}


def counts_approximation(rows, classes, n_f, n_c):
    free = []
    for r in rows:
        c = classes[r["stimulus_id"]]
        if c in ("floor-only", "neither"):
            free.append(r["a_H"])
        if c in ("ceiling-only", "neither"):
            free.append(r["a_L"])
    m = float(np.mean(free)) if free else 0.0
    return {"m_mean_shift_unpinned_poles": m,
            "approx_PAG": m * (n_c - n_f) / len(rows) if rows else None,
            "observed_PAG_stimulus_mean": float(np.mean([r["pag"] for r in rows]))}


def opus_d_counts(stimuli, field, stratum):
    units = [json.loads(l) for l in open(ROOT / "results/per_unit.jsonl")]
    cell = defaultdict(dict)
    for u in units:
        if u["arm"] == "D" and stimuli[u["stimulus_id"]]["competence_label"] == stratum:
            v = u.get(f"{field}_mean")
            cell[u["stimulus_id"]][u["pole"]] = (v is not None
                                                 and abs(v - BOUND[u["pole"]]) < EPS)
    c = Counter("both" if p["high"] and p["low"] else "ceiling-only" if p["high"]
                else "floor-only" if p["low"] else "neither" for p in cell.values())
    return dict(c)


def usage_summary(out: Path):
    recs = [json.loads(l) for l in open(out / "calls.jsonl")]
    ok = [r for r in recs if r.get("usage")]
    reasoning = [((r["usage"].get("completion_tokens_details") or {})
                  .get("reasoning_tokens") or 0) for r in ok]
    return {"n_attempts": len(recs), "n_invalid": sum(not r["valid"] for r in recs),
            "returned_models": dict(Counter(r.get("returned_model") for r in ok)),
            "prompt_tokens_mean": statistics.mean(r["usage"]["prompt_tokens"] for r in ok),
            "completion_tokens_mean": statistics.mean(
                r["usage"]["completion_tokens"] for r in ok),
            "reasoning_tokens_mean": statistics.mean(reasoning),
            "share_with_reasoning_tokens": sum(x > 0 for x in reasoning) / len(reasoning)}


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--out", default=str(HERE / "results"))
    args = ap.parse_args()
    out = Path(args.out).resolve()
    units, stimuli, preds = load(out)

    registered = A.analyze(A.build_deltas(units, stimuli))
    T = unit_table(units)
    sign_rule, exploratory = {}, {}
    for key, cell in preds["cells"].items():
        field, stratum = cell["field"], cell["stratum"]
        rows = [r for r in shift_rows(T, stimuli, field) if r["competence"] == stratum]
        sign_rule[key] = {"primary": cell["primary"], **check_prediction(cell, rows)}
        exploratory[key] = {
            "status": "EXPLORATORY",
            "PAG_by_pinning_class": class_means(rows, cell["classes"]),
            "counts_approximation": counts_approximation(rows, cell["classes"],
                                                         cell["n_F"], cell["n_C"]),
            "opus_D_arm_counts_same_stimuli": opus_d_counts(stimuli, field, stratum),
        }
    res = {"judge": "GPT-5.6 Sol (gpt-5.6-sol), OpenAI API direct",
           "plan": "second_judge/PREREGISTRATION.md",
           "registered_6_1": registered, "registered_6_2_sign_rule": sign_rule,
           "exploratory_6_3": exploratory, "usage": usage_summary(out)}
    (out / "analysis_sol.json").write_text(json.dumps(res, indent=2) + "\n")

    p = registered["primary_PAG_weak"]
    print(f"PRIMARY PAG_weak (overall): {p['mean']:+.3f} BCa {p['ci95_bca']} "
          f"p = {p['wilcoxon_p']:.4g} ({p['n_nonzero']}/{p['n']} nonzero)")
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
    print(f"\nwrote {(out / 'analysis_sol.json').relative_to(ROOT)}")


if __name__ == "__main__":
    main()
