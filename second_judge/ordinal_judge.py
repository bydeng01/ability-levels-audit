#!/usr/bin/env python3
"""Cumulative-probit model of analysis/ordinal_model.py fitted to another judge's ratings.

Reads <results>/per_rep_scores_{D,profile}.jsonl; writes <results>/ordinal_model.json.
Per field|stratum cell: unit and free thresholds, cluster-robust standard error,
source-run bootstrap (unit thresholds), refits without stimuli whose low pole is
always 1 or whose high pole is always 5, synthetic audits from the fitted model and
from the fitted model with a_L = a_H, and parameters at their search bounds.

Run from the repository root:
  python3 second_judge/ordinal_judge.py --results second_judge/results
"""
from __future__ import annotations

import argparse
import json
import os
import sys

for _v in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS",
           "VECLIB_MAXIMUM_THREADS", "NUMEXPR_NUM_THREADS"):
    os.environ.setdefault(_v, "1")
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
from scipy import stats

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT / "analysis"))
import ordinal_model as OM  # noqa: E402

POLES, ARMS = OM.POLES, OM.ARMS
FIELDS = ("overall", "scaffolding", "productive_struggle", "assistance_calibration",
          "elicitation")


def load_stimuli() -> dict:
    return {json.loads(l)["stimulus_id"]: json.loads(l)
            for l in open(ROOT / "corpus/stimuli.jsonl")}


def load_reps(results: Path) -> dict:
    """{(stimulus, arm, pole): {field: [r0, r1, r2]}} from the two stage files."""
    rows = defaultdict(dict)
    for stage in ("D", "profile"):
        for line in open(results / f"per_rep_scores_{stage}.jsonl"):
            r = json.loads(line)
            rows[(r["stimulus_id"], r["arm"], r["pole"])][r["rep"]] = r["scores"]
    reps = {}
    for key, by_rep in rows.items():
        if sorted(by_rep) != [0, 1, 2]:
            raise SystemExit(f"{key}: repetitions {sorted(by_rep)}")
        reps[key] = {f: [by_rep[i][f] for i in range(3)] for f in FIELDS}
    return reps


def stratum_sids(stimuli: dict, stratum: str) -> list:
    return sorted(s for s, st in stimuli.items() if st["competence_label"] == stratum)


def make_data(reps, field, stimuli, sids):
    triples = {(s, p, a): reps[(s, a, p)][field] for s in sids for p in POLES for a in ARMS}
    if any(v is None for t in triples.values() for v in t):
        raise SystemExit(f"{field}: unparsed ratings; the model needs complete triples")
    return OM.Data(triples, {s: stimuli[s]["source_run"] for s in sids})


def at_bounds(x, free, tol=1e-3) -> list:
    names = ([f"beta_{p}_{a}" for p in POLES for a in ARMS]
             + ["log_sigma", "log_omega", "log_tau_high", "log_tau_low"]
             + (["g2", "g3"] if free else []))
    return [n for n, v, (lo, hi) in zip(names, x, OM.bounds(free))
            if v - lo < tol or hi - v < tol]


_CACHE = {}


def _boot_one(args):
    results, field, stratum, free, seed, x0 = args
    if results not in _CACHE:
        _CACHE[results] = (load_reps(Path(results)), load_stimuli())
    reps, stimuli = _CACHE[results]
    runs = defaultdict(list)
    for s in stratum_sids(stimuli, stratum):
        runs[stimuli[s]["source_run"]].append(s)
    keys = sorted(runs)
    rng = np.random.default_rng(seed)
    pick = rng.choice(len(keys), len(keys), replace=True)
    triples, cl = {}, {}
    for j, kix in enumerate(pick):
        for s in runs[keys[kix]]:
            t = f"{s}_{j}"
            cl[t] = f"c{j}"
            for p in POLES:
                for a in ARMS:
                    triples[(t, p, a)] = reps[(s, a, p)][field]
    res = OM.fit(OM.Data(triples, cl), free, x0)
    return OM.latent_effects(res.x)


def analyse_field(results, reps, stimuli, field, stratum, n_boot, free, workers):
    sids = stratum_sids(stimuli, stratum)
    data = make_data(reps, field, stimuli, sids)
    res = OM.fit(data, free)
    eff = OM.latent_effects(res.x)
    beta, sigma, omega, tau, theta = OM.unpack(res.x, free)
    se = OM.sandwich_se(res.x, data, free)
    n_runs = len({stimuli[s]["source_run"] for s in sids})
    out = {"field": field, "stratum": stratum, "thresholds": "free" if free else "unit",
           "converged": bool(res.success), "neg_loglik": float(res.fun),
           "params_at_search_bound": at_bounds(res.x, free),
           "sigma": float(sigma), "omega": float(omega), "tau": tau.tolist(),
           "theta": theta.tolist(), "beta": beta.tolist(), **eff,
           "PAG_se_cluster_robust": se,
           "PAG_wald_p_t": (float(2 * stats.t.sf(abs(eff["PAG"]) / se, n_runs - 1))
                            if se > 0 else None),
           "n_stimuli": len(sids), "n_source_runs": n_runs}

    rule = {"without_floored_low_poles":
            lambda s: all(r == 1 for a in ARMS for r in reps[(s, a, "low")][field]),
            "without_ceiling_high_poles":
            lambda s: all(r == 5 for a in ARMS for r in reps[(s, a, "high")][field])}
    for name, pinned in rule.items():
        drop = [s for s in sids if pinned(s)]
        if drop:
            keep = [s for s in sids if s not in drop]
            r2 = OM.fit(make_data(reps, field, stimuli, keep), free, res.x)
            out[name] = {"n_stimuli": len(keep), "converged": bool(r2.success),
                         "params_at_search_bound": at_bounds(r2.x, free),
                         **OM.latent_effects(r2.x)}
        else:
            out[name] = {"n_dropped": 0}

    clusters = [stimuli[s]["source_run"] for s in sids]
    cl_map = {f"s{i:02d}": c for i, c in enumerate(clusters)}
    rng = np.random.default_rng(OM.SEED)
    sims = {"fitted": [], "latent_PAG_0": []}
    for _ in range(2000):
        sims["fitted"].append(OM.observed_summary(
            OM.simulate(res.x, free, clusters, rng), cl_map))
        sims["latent_PAG_0"].append(OM.observed_summary(
            OM.simulate(res.x, free, clusters, rng, shift=(eff["a_H"], eff["a_H"])),
            cl_map))
    out["model_check"] = {
        k: {"mean_rating_scale_PAG": float(np.mean([d["PAG"] for d in v])),
            "sd_rating_scale_PAG": float(np.std([d["PAG"] for d in v])),
            "mean_n_pinned_low": float(np.mean([d["low"]["n_pinned"] for d in v])),
            "mean_n_pinned_any": float(np.mean([d["any"]["n_pinned"] for d in v])),
            "reject_rate_0.05": float(np.mean([d["p"] < 0.05 for d in v]))}
        for k, v in sims.items()}
    out["observed"] = OM.observed_summary(data.triples,
                                          {s: stimuli[s]["source_run"] for s in sids})

    if n_boot:
        seeds = np.random.default_rng(OM.SEED).integers(0, 2**31, n_boot)
        jobs = [(str(results), field, stratum, free, int(sd), res.x) for sd in seeds]
        with ProcessPoolExecutor(workers) as ex:
            boots = list(ex.map(_boot_one, jobs, chunksize=4))
        for k in ("a_H", "a_L", "PAG"):
            v = np.array([b[k] for b in boots])
            out[f"{k}_boot_ci95"] = [float(np.percentile(v, 2.5)),
                                     float(np.percentile(v, 97.5))]
        out["n_boot"] = n_boot
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--results", required=True)
    ap.add_argument("--cells", default="overall|weak,productive_struggle|weak,overall|strong",
                    help="comma-separated field|stratum pairs")
    ap.add_argument("--boot", type=int, default=1000)
    ap.add_argument("--workers", type=int, default=10)
    args = ap.parse_args()
    results = Path(args.results).resolve()
    reps, stimuli = load_reps(results), load_stimuli()
    out = {"status": "EXPLORATORY; post hoc; no judge calls",
           "model": "analysis/ordinal_model.py (imported unmodified)",
           "results_dir": os.path.relpath(results, ROOT), "results": []}
    for cell in args.cells.split(","):
        field, stratum = cell.split("|")
        for free in (False, True):
            r = analyse_field(results, reps, stimuli, field, stratum,
                              args.boot if not free else 0, free, args.workers)
            out["results"].append(r)
            print(f"{field}|{stratum} {r['thresholds']:4s} conv={r['converged']} "
                  f"bound={r['params_at_search_bound']} a_H={r['a_H']:+.3f} "
                  f"a_L={r['a_L']:+.3f} PAG={r['PAG']:+.3f} se={r['PAG_se_cluster_robust']:.3f} "
                  f"p={r['PAG_wald_p_t']:.3g} boot={r.get('PAG_boot_ci95')} "
                  f"obs={r['observed']['PAG']:+.3f}", flush=True)
    path = results / "ordinal_model.json"
    path.write_text(json.dumps(out, indent=1) + "\n")
    print("wrote", os.path.relpath(path, ROOT))


if __name__ == "__main__":
    main()
