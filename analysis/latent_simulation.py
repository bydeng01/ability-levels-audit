#!/usr/bin/env python3
"""Post-hoc simulation: synthetic audits with known latent profile shifts.

Audits are drawn from the ordinal_model.py fit to weak-stratum productive_struggle
(unit thresholds), with the study's design (30 stimuli, 18 source runs, 2 poles, 3 arms,
3 ratings per unit). Set by hand: a_p, with beta_{p,P_adv} = beta_{p,P_nov} + a_p;
latent PAG = a_L - a_H.

Each audit is analysed three ways:
  naive     registered endpoint (rating-scale PAG, run means, exact signed rank)
  split     same endpoint by pinning class
  ordinal   probit refit; Wald t on latent PAG, run-clustered SE (17 df)

No judge calls. Run from the repository root:
    python3 analysis/latent_simulation.py [--reps 400] [--workers 10]
"""
from __future__ import annotations

import argparse
import json
import os
import sys

# one BLAS thread per worker process (avoids oversubscription)
for _v in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS",
           "VECLIB_MAXIMUM_THREADS", "NUMEXPR_NUM_THREADS"):
    os.environ.setdefault(_v, "1")
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
from scipy import stats

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "analysis"))
import analyze as A  # noqa: E402  frozen estimator
import ordinal_model as O  # noqa: E402
import robustness_checks as R  # noqa: E402

FIELD = "productive_struggle"
SEED = 20261201
DELTA = 0.4          # latent PAG in S2, S3
DEEP = 0.5           # S5: low poles with latent P_nov location < DEEP
DEEP_EXTRA = 0.6     # rise by this under P_adv


def scenarios(x_hat):
    eff = O.latent_effects(x_hat)
    d = eff["a_H"]                      # fitted latent high-pole shift, used as severity
    beta = O.unpack(x_hat, False)[0]
    inward = beta.copy()
    inward[0] -= 1.0                    # high pole one point lower in every arm
    inward[1] += 1.0                    # low pole one point higher in every arm
    return {
        "S0 no profile effect": dict(shift=(0.0, 0.0), truth=0.0),
        "S1 common severity shift": dict(shift=(d, d), truth=0.0),
        "S2 preference only": dict(shift=(-DELTA / 2, DELTA / 2), truth=DELTA),
        "S3 severity + preference": dict(shift=(d - DELTA / 2, d + DELTA / 2), truth=DELTA),
        "S4 severity, poles one point inward": dict(shift=(d, d), truth=0.0, beta=inward),
        "S5 severity, deep floor poles rise unseen": dict(shift=(d, d), truth=None, deep=True),
        "_meta": dict(severity=d, fitted=eff),
    }


def _classify(triples, s):
    low = all(all(r == 1 for r in triples[(s, "low", a)]) for a in O.ARMS)
    high = all(all(r == 5 for r in triples[(s, "high", a)]) for a in O.ARMS)
    return {(True, False): "floor", (False, True): "ceiling",
            (True, True): "both", (False, False): "neither"}[(low, high)]


def _one(job):
    name, spec, x_hat, clusters, seed = job
    rng = np.random.default_rng(seed)
    extra = None
    truth = spec["truth"]
    if spec.get("deep"):
        extra = lambda mu_low_nov: DEEP_EXTRA if mu_low_nov < DEEP else 0.0
    triples, lat_low = _simulate_tracking(x_hat, clusters, rng, spec, extra)
    cl_map = {f"s{i:02d}": c for i, c in enumerate(clusters)}
    obs = O.observed_summary(triples, cl_map)
    m = {k: float(np.mean(v)) for k, v in triples.items()}
    by_class = defaultdict(list)
    for s in sorted(cl_map):
        pag = ((m[(s, "high", "P_nov")] - m[(s, "low", "P_nov")])
               - (m[(s, "high", "P_adv")] - m[(s, "low", "P_adv")]))
        by_class[_classify(triples, s)].append(pag)
    if truth is None:   # S5: average latent PAG over this audit's stimuli
        truth = float(np.mean([DEEP_EXTRA if mu < DEEP else 0.0 for mu in lat_low]))
    data = O.Data(triples, cl_map)
    res = O.fit(data, False, x_hat)
    eff = O.latent_effects(res.x)
    se = O.sandwich_se(res.x, data, False)
    p_ord = float(2 * stats.t.sf(abs(eff["PAG"]) / se, len(set(clusters)) - 1)) if se > 0 else 1.0
    return {"scenario": name, "seed": seed, "truth": truth,
            "naive_PAG": obs["PAG"], "naive_p": obs["p"],
            "split_low": obs["low"], "split_any": obs["any"],
            "class_n": {k: len(v) for k, v in by_class.items()},
            "class_mean_PAG": {k: float(np.mean(v)) for k, v in by_class.items()},
            "ord_PAG": eff["PAG"], "ord_a_H": eff["a_H"], "ord_a_L": eff["a_L"],
            "ord_se": se, "ord_p": p_ord, "ord_converged": bool(res.success)}


def _simulate_tracking(x_hat, clusters, rng, spec, extra):
    """O.simulate plus each stimulus's latent P_nov low-pole location (no unit term),
    for S5's true PAG."""
    beta, sigma, omega, tau, theta = O.unpack(x_hat, False)
    beta = beta.copy() if spec.get("beta") is None else np.array(spec["beta"], float)
    beta[0, O.ADV] = beta[0, O.NOV] + spec["shift"][0]
    beta[1, O.ADV] = beta[1, O.NOV] + spec["shift"][1]
    out, lat_low = {}, []
    for i, _ in enumerate(clusters):
        s = f"s{i:02d}"
        for pi, p in enumerate(O.POLES):
            u = rng.normal(0, tau[pi])
            if pi == 1:
                lat_low.append(beta[1, O.NOV] + u)
            for ai, a in enumerate(O.ARMS):
                mu = beta[pi, ai] + u + rng.normal(0, omega)
                if extra is not None and pi == 1 and ai == O.ADV:
                    mu += extra(beta[1, O.NOV] + u)
                y = mu + sigma * rng.normal(size=3)
                out[(s, p, a)] = list(1 + np.searchsorted(theta, y))
    return out, lat_low


def summarise(records):
    out = {}
    for name in sorted({r["scenario"] for r in records}):
        rs = [r for r in records if r["scenario"] == name]
        f = lambda key: np.array([r[key] for r in rs], float)
        sub = lambda d, k: np.array([r[d][k] for r in rs], float)
        cls = {c: {"mean_n": float(np.mean([r["class_n"].get(c, 0) for r in rs])),
                   "mean_PAG": float(np.nanmean([r["class_mean_PAG"].get(c, np.nan) for r in rs]))}
               for c in ("floor", "ceiling", "both", "neither")}
        out[name] = {
            "reps": len(rs), "true_latent_PAG": float(np.mean(f("truth"))),
            "naive": {"mean": float(f("naive_PAG").mean()),
                      "reject_0.05": float((f("naive_p") < 0.05).mean())},
            "split_low": {"mean_n_pinned": float(sub("split_low", "n_pinned").mean()),
                          "pinned_contribution": float(sub("split_low", "pinned_contribution").mean()),
                          "free_contribution": float(sub("split_low", "free_contribution").mean()),
                          "free_reject_0.05": float((sub("split_low", "free_p") < 0.05).mean())},
            "split_any": {"mean_n_pinned": float(sub("split_any", "n_pinned").mean()),
                          "pinned_contribution": float(sub("split_any", "pinned_contribution").mean()),
                          "free_contribution": float(sub("split_any", "free_contribution").mean()),
                          "free_reject_0.05": float((sub("split_any", "free_p") < 0.05).mean())},
            "by_pinning_class": cls,
            "ordinal": {"mean": float(f("ord_PAG").mean()),
                        "bias": float((f("ord_PAG") - f("truth")).mean()),
                        "reject_0.05": float((f("ord_p") < 0.05).mean()),
                        "coverage_95": float(np.mean(np.abs(f("ord_PAG") - f("truth"))
                                                     <= stats.t.ppf(0.975, 17) * f("ord_se"))),
                        "converged": float(np.mean([r["ord_converged"] for r in rs]))},
        }
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--reps", type=int, default=400)
    ap.add_argument("--workers", type=int, default=10)
    ap.add_argument("--out", default=str(ROOT / "analysis/out/latent_simulation.json"))
    args = ap.parse_args()

    meta, units, stimuli = A.load(False)
    sids = R._weak(stimuli)
    clusters = [stimuli[s]["source_run"] for s in sids]
    x_hat = O.fit(O.real_data(FIELD, stimuli, sids), False).x
    sc = scenarios(x_hat)
    meta_info = sc.pop("_meta")
    jobs = []
    for k, (name, spec) in enumerate(sc.items()):
        # S5 reuses S1's seeds: same draws plus the deep-pole shift
        base = 1 if name.startswith("S5") else k
        for i in range(args.reps):
            jobs.append((name, spec, x_hat, clusters, SEED + 100_000 * base + i))
    with ProcessPoolExecutor(args.workers) as ex:
        records = list(ex.map(_one, jobs, chunksize=4))
    res = {"status": "POST-HOC; exploratory; no new judge calls",
           "field": FIELD, "x_hat": x_hat.tolist(), **meta_info,
           "delta": DELTA, "deep_cut": DEEP, "deep_extra": DEEP_EXTRA,
           "summary": summarise(records), "records": records}
    Path(args.out).write_text(json.dumps(res, indent=1, default=lambda o: o.tolist()))
    print(json.dumps(res["summary"], indent=1))
    print("wrote", args.out)


if __name__ == "__main__":
    main()
