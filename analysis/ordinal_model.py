#!/usr/bin/env python3
"""Post-hoc cumulative-probit mixed model of the weak-stratum integer ratings.

No new judge calls. Reads analyze.load(), robustness_checks._reps();
writes analysis/out/ordinal_model.json.

Model, for weak-stratum stimulus s, pole p, arm a and repetition r:

    rating = k   iff   theta_{k-1} < mu_{s,p,a} + sigma * e_r <= theta_k,   e_r ~ N(0, 1)
    mu_{s,p,a} = beta_{p,a} + u_{s,p} + v_{s,p,a}
    u_{s,p}   ~ N(0, tau_p^2)    stimulus-pole level
    v_{s,p,a} ~ N(0, omega^2)    unit level, shared by the three repetitions

theta_1 = 1.5, theta_4 = 4.5 fixed (Liddell & Kruschke 2018): latent units are rating
points; theta_2, theta_3 = 2.5, 3.5 ("unit") or estimated ("free").
Latent pole shift a_p = beta_{p,P_adv} - beta_{p,P_nov}; latent PAG = a_L - a_H.

Run from the repository root:  python3 analysis/ordinal_model.py [--boot 1000]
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
from scipy import special, stats
from scipy.optimize import minimize

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "analysis"))
import analyze as A  # noqa: E402  frozen estimator
import robustness_checks as R  # noqa: E402

POLES = ("high", "low")
ARMS = A.ARMS                      # ("D", "P_nov", "P_adv")
NOV, ADV = ARMS.index("P_nov"), ARMS.index("P_adv")
# Fixed standard-normal grids for u and v, scaled by tau and omega: keeps the
# log-likelihood smooth for the finite-difference Hessian in sandwich_se.
NU, NV = 401, 41
ZU = np.linspace(-6.0, 6.0, NU)
WU = stats.norm.pdf(ZU) / stats.norm.pdf(ZU).sum()
ZV = np.linspace(-5.0, 5.0, NV)
WV = stats.norm.pdf(ZV) / stats.norm.pdf(ZV).sum()
BOUNDS_LOG = {"sigma": (np.log(0.05), np.log(3.0)), "omega": (np.log(0.02), np.log(3.0)),
              "tau": (np.log(0.05), np.log(6.0))}
SEED = 20261130


# ------------------------------------------------------------------------- data
class Data:
    """Ratings arranged as groups (stimulus x pole), each with one rating pattern per arm.
    A pattern is the sorted triple of integer ratings, so the likelihood is computed once
    per distinct pattern."""

    def __init__(self, triples, cluster_of_stimulus):
        # triples: {(stimulus, pole, arm): [r1, r2, r3]}
        pats, groups = {}, []
        stims = sorted({k[0] for k in triples})
        for s in stims:
            for pi, p in enumerate(POLES):
                idx = [pats.setdefault(tuple(sorted(triples[(s, p, a)])), len(pats))
                       for a in ARMS]
                groups.append((pi, idx, cluster_of_stimulus[s], s))
        self.patterns = list(pats)
        self.counts = np.zeros((len(pats), 5))
        for key, i in pats.items():
            for r in key:
                self.counts[i, r - 1] += 1
        self.pole = np.array([g[0] for g in groups])
        self.pidx = np.array([g[1] for g in groups])
        self.cluster = [g[2] for g in groups]
        self.stimulus = [g[3] for g in groups]
        self.triples = triples


def real_data(field, stimuli, sids=None):
    reps = R._reps()
    sids = R._weak(stimuli) if sids is None else sids
    triples = {(s, p, a): reps[(s, a, p)][field] for s in sids for p in POLES for a in ARMS}
    return Data(triples, {s: stimuli[s]["source_run"] for s in sids})


# ------------------------------------------------------------------- likelihood
def n_params(free):
    return 12 if free else 10


def unpack(x, free):
    beta = np.asarray(x[:6]).reshape(2, 3)
    sigma, omega, tau_h, tau_l = np.exp(x[6:10])
    if free:
        g = np.exp([0.0, x[10], x[11]])
        g = 3.0 * g / g.sum()
        theta = np.array([1.5, 1.5 + g[0], 1.5 + g[0] + g[1], 4.5])
    else:
        theta = np.array([1.5, 2.5, 3.5, 4.5])
    return beta, sigma, omega, np.array([tau_h, tau_l]), theta


def group_loglik(x, data, free):
    beta, sigma, omega, tau, theta = unpack(x, free)
    out = np.empty(len(data.pole))
    for pi in (0, 1):
        sel = data.pole == pi
        if not sel.any():
            continue
        logprod = np.zeros((sel.sum(), NU))
        for ai in range(3):
            # unit locations mu = beta + u + v on the (u, v) node grid
            pts = beta[pi, ai] + tau[pi] * ZU[:, None] + omega * ZV[None, :]   # (NU, NV)
            cdf = special.ndtr((theta[None, None, :] - pts[..., None]) / sigma)
            P = np.diff(np.concatenate([np.zeros(pts.shape + (1,)), cdf,
                                        np.ones(pts.shape + (1,))], -1), axis=-1)
            logh = np.log(np.clip(P, 1e-300, None)) @ data.counts.T          # (NU, NV, npat)
            h = np.einsum("uvj,v->uj", np.exp(logh), WV)
            logprod += np.log(np.clip(h[:, data.pidx[sel, ai]].T, 1e-300, None))
        m = logprod.max(1, keepdims=True)
        out[sel] = m[:, 0] + np.log(np.exp(logprod - m) @ WU)
    return out


# -------------------------------------------------------------------------- fit
def start(data, free):
    beta = np.zeros((2, 3))
    for pi in (0, 1):
        for ai, a in enumerate(ARMS):
            beta[pi, ai] = np.mean([np.mean(data.triples[(s, POLES[pi], a)])
                                    for s in sorted({k[0] for k in data.triples})])
    sd = [np.std([np.mean(data.triples[(s, POLES[pi], "D")])
                  for s in sorted({k[0] for k in data.triples})]) for pi in (0, 1)]
    x = list(beta.ravel()) + [np.log(0.2), np.log(0.3),
                              np.log(max(sd[0], 0.3)), np.log(max(sd[1], 0.3))]
    return np.array(x + ([0.0, 0.0] if free else []))


def bounds(free):
    b = [(-10, 15)] * 6 + [BOUNDS_LOG["sigma"], BOUNDS_LOG["omega"],
                            BOUNDS_LOG["tau"], BOUNDS_LOG["tau"]]
    return b + ([(-4, 4), (-4, 4)] if free else [])


def fit(data, free=False, x0=None):
    def nll(x):
        return -group_loglik(x, data, free).sum()
    x0 = start(data, free) if x0 is None else np.asarray(x0, float)
    res = minimize(nll, x0, method="L-BFGS-B", bounds=bounds(free),
                   options={"maxiter": 3000, "maxfun": 30000})
    if not res.success:   # polish once from where it stopped
        res = minimize(nll, res.x, method="L-BFGS-B", bounds=bounds(free),
                       options={"maxiter": 3000, "maxfun": 30000})
    return res


def latent_effects(x):
    beta = np.asarray(x[:6]).reshape(2, 3)
    a_h = beta[0, ADV] - beta[0, NOV]
    a_l = beta[1, ADV] - beta[1, NOV]
    return {"a_H": float(a_h), "a_L": float(a_l), "PAG": float(a_l - a_h)}


PAG_VEC = np.zeros(6)
PAG_VEC[[0 * 3 + NOV, 1 * 3 + ADV]] = 1.0       # +beta_H,nov +beta_L,adv
PAG_VEC[[0 * 3 + ADV, 1 * 3 + NOV]] = -1.0      # -beta_H,adv -beta_L,nov


def _num_grad(f, x, eps):
    g = []
    for i in range(len(x)):
        e = np.zeros_like(x)
        e[i] = eps
        g.append((f(x + e) - f(x - e)) / (2 * eps))
    return np.array(g)


def sandwich_se(x, data, free, eps=1e-3):
    """Cluster-robust (source-run) standard error of the latent PAG: H^-1 B H^-1 with B
    the outer product of per-run scores, scaled by G / (G - 1)."""
    x = np.asarray(x, float)
    runs = sorted(set(data.cluster))
    col = np.array([runs.index(c) for c in data.cluster])

    def cl_loglik(z):
        return np.bincount(col, weights=group_loglik(z, data, free), minlength=len(runs))
    k = len(x)
    E = np.eye(k) * eps
    S = np.array([(cl_loglik(x + E[i]) - cl_loglik(x - E[i])) / (2 * eps) for i in range(k)])
    f = lambda z: group_loglik(z, data, free).sum()
    f0 = f(x)
    Hm = np.zeros((k, k))
    for i in range(k):
        Hm[i, i] = (f(x + 2 * E[i]) - 2 * f0 + f(x - 2 * E[i])) / (4 * eps ** 2)
        for j in range(i):
            Hm[i, j] = Hm[j, i] = (f(x + E[i] + E[j]) - f(x + E[i] - E[j])
                                   - f(x - E[i] + E[j]) + f(x - E[i] - E[j])) / (4 * eps ** 2)
    G = len(runs)
    Hinv = np.linalg.pinv(-Hm)
    V = Hinv @ (S @ S.T) @ Hinv * G / (G - 1)
    c = np.concatenate([PAG_VEC, np.zeros(k - 6)])
    return float(np.sqrt(max(c @ V @ c, 0.0)))


# ------------------------------------------------------------------- simulation
def simulate(x, free, clusters, rng, shift=None, beta_override=None, extra_low=None):
    """Draw one synthetic audit; returns {(stim, pole, arm): [r, r, r]}.

    clusters: one source-run id per stimulus. shift = (a_H, a_L) sets
    beta_adv = beta_nov + shift; extra_low(mu_low_nov) adds a P_adv low-pole shift."""
    beta, sigma, omega, tau, theta = unpack(x, free)
    beta = beta.copy() if beta_override is None else np.array(beta_override, float)
    if shift is not None:
        beta[0, ADV] = beta[0, NOV] + shift[0]
        beta[1, ADV] = beta[1, NOV] + shift[1]
    out = {}
    for i, _ in enumerate(clusters):
        s = f"s{i:02d}"
        for pi, p in enumerate(POLES):
            u = rng.normal(0, tau[pi])
            for ai, a in enumerate(ARMS):
                mu = beta[pi, ai] + u + rng.normal(0, omega)
                if extra_low is not None and pi == 1 and ai == ADV:
                    mu += extra_low(beta[1, NOV] + u)
                y = mu + sigma * rng.normal(size=3)
                out[(s, p, a)] = list(1 + np.searchsorted(theta, y))
    return out


# --------------------------------------------------------------- observed-scale
def observed_summary(triples, cluster_of_stimulus):
    """Rating-scale PAG, its pinned/unpinned split and exact signed-rank tests."""
    stims = sorted({k[0] for k in triples})
    m = {k: float(np.mean(v)) for k, v in triples.items()}

    def pag(s):
        return ((m[(s, "high", "P_nov")] - m[(s, "low", "P_nov")])
                - (m[(s, "high", "P_adv")] - m[(s, "low", "P_adv")]))

    def low_floor(s):
        return all(all(r == 1 for r in triples[(s, "low", a)]) for a in ARMS)

    def high_ceiling(s):
        return all(all(r == 5 for r in triples[(s, "high", a)]) for a in ARMS)

    def cmeans(S):
        g = defaultdict(list)
        for s in S:
            g[cluster_of_stimulus[s]].append(pag(s))
        return np.array([np.mean(g[c]) for c in sorted(g)])

    n_runs = len({cluster_of_stimulus[s] for s in stims})
    w = defaultdict(int)
    for s in stims:
        w[cluster_of_stimulus[s]] += 1
    # contribution of a subset to the all-stimulus mean of source-run means
    contrib = lambda S: float(sum(pag(s) / (n_runs * w[cluster_of_stimulus[s]]) for s in S))
    allc = cmeans(stims)
    out = {"PAG": float(allc.mean()), "p": exact_p(allc)}
    # "low": low pole at 1 throughout (paper's split); "any": either pole at its bound
    # throughout
    for name, rule in (("low", low_floor), ("any", lambda s: low_floor(s) or high_ceiling(s))):
        pin = [s for s in stims if rule(s)]
        free = [s for s in stims if not rule(s)]
        fc = cmeans(free) if free else np.array([])
        out[name] = {"n_pinned": len(pin), "pinned_contribution": contrib(pin),
                     "free_contribution": contrib(free),
                     "free_PAG": float(fc.mean()) if len(fc) else float("nan"),
                     "free_p": exact_p(fc) if len(fc) else 1.0,
                     "free_n_clusters": int(len(fc))}
    return out


def exact_p(vals):
    """The frozen exact signed-rank p (analyze.wilcoxon_report) without its BCa step."""
    vals = np.asarray(vals, float)
    nz = vals[np.abs(vals) > A.ZERO_TOL]
    if len(nz) == 0:
        return 1.0
    ranks = stats.rankdata(np.round(np.abs(nz), 12), method="average")
    doubled = np.rint(2 * ranks).astype(int)
    total = int(doubled.sum())
    plus = int(doubled[nz > 0].sum())
    tail = min(plus, total - plus)
    counts = {0: 1}
    for r in doubled:
        upd = dict(counts)
        for sub, n in counts.items():
            upd[sub + int(r)] = upd.get(sub + int(r), 0) + n
        counts = upd
    lower = sum(n for sub, n in counts.items() if sub <= tail)
    return min(1.0, 2 * lower / 2 ** len(nz))


# ----------------------------------------------------------------- real data
_LOADED = None


def _boot_one(args):
    global _LOADED
    field, free, seed, x0 = args
    if _LOADED is None:
        _LOADED = A.load(False)
    meta, units, stimuli = _LOADED
    sids = R._weak(stimuli)
    runs = defaultdict(list)
    for s in sids:
        runs[stimuli[s]["source_run"]].append(s)
    keys = sorted(runs)
    rng = np.random.default_rng(seed)
    pick = rng.choice(len(keys), len(keys), replace=True)
    reps = R._reps()
    triples, cl = {}, {}
    for j, kix in enumerate(pick):
        for s in runs[keys[kix]]:
            t = f"{s}_{j}"
            cl[t] = f"c{j}"
            for p in POLES:
                for a in ARMS:
                    triples[(t, p, a)] = reps[(s, a, p)][field]
    res = fit(Data(triples, cl), free, x0)
    return latent_effects(res.x)


def analyse_field(field, stimuli, n_boot, free=False, workers=10):
    sids = R._weak(stimuli)
    data = real_data(field, stimuli, sids)
    res = fit(data, free)
    eff = latent_effects(res.x)
    beta, sigma, omega, tau, theta = unpack(res.x, free)
    se = sandwich_se(res.x, data, free)
    out = {"field": field, "thresholds": "free" if free else "unit",
           "converged": bool(res.success), "neg_loglik": float(res.fun),
           "sigma": float(sigma), "omega": float(omega), "tau": tau.tolist(),
           "theta": theta.tolist(), "beta": beta.tolist(), **eff,
           "PAG_se_cluster_robust": se,
           "PAG_wald_p_t": (float(2 * stats.t.sf(abs(eff["PAG"]) / se,
                                                 len({stimuli[s]["source_run"] for s in sids}) - 1))
                            if se > 0 else None)}

    # Refit without stimuli whose low pole is at 1 in every arm and rep.
    reps = R._reps()
    floored = [s for s in sids if all(all(r == 1 for r in reps[(s, a, "low")][field])
                                      for a in ARMS)]
    if floored:
        keep = [s for s in sids if s not in floored]
        r2 = fit(real_data(field, stimuli, keep), free, res.x)
        out["without_floored_low_poles"] = {"n_stimuli": len(keep), **latent_effects(r2.x)}

    # Rating-scale PAG from synthetic audits: fitted model, and fitted with a_L = a_H
    # (latent PAG = 0); cf. the clip construction in robustness_checks.py.
    clusters = [stimuli[s]["source_run"] for s in sids]
    cl_map = {f"s{i:02d}": c for i, c in enumerate(clusters)}
    rng = np.random.default_rng(SEED)
    sims = {"fitted": [], "latent_PAG_0": []}
    for _ in range(2000):
        sims["fitted"].append(observed_summary(simulate(res.x, free, clusters, rng), cl_map))
        sims["latent_PAG_0"].append(observed_summary(
            simulate(res.x, free, clusters, rng, shift=(eff["a_H"], eff["a_H"])), cl_map))
    out["model_check"] = {
        k: {"mean_rating_scale_PAG": float(np.mean([d["PAG"] for d in v])),
            "sd_rating_scale_PAG": float(np.std([d["PAG"] for d in v])),
            "mean_n_pinned_low": float(np.mean([d["low"]["n_pinned"] for d in v])),
            "mean_n_pinned_any": float(np.mean([d["any"]["n_pinned"] for d in v])),
            "reject_rate_0.05": float(np.mean([d["p"] < 0.05 for d in v]))}
        for k, v in sims.items()}
    out["observed"] = observed_summary(data.triples, {s: stimuli[s]["source_run"] for s in sids})

    if n_boot:
        seeds = np.random.default_rng(SEED).integers(0, 2**31, n_boot)
        with ProcessPoolExecutor(workers) as ex:
            boots = list(ex.map(_boot_one, [(field, free, int(sd), res.x) for sd in seeds],
                                chunksize=4))
        for k in ("a_H", "a_L", "PAG"):
            v = np.array([b[k] for b in boots])
            out[f"{k}_boot_ci95"] = [float(np.percentile(v, 2.5)), float(np.percentile(v, 97.5))]
        out["n_boot"] = n_boot
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--boot", type=int, default=1000)
    ap.add_argument("--fields", default="productive_struggle,overall")
    ap.add_argument("--out", default=str(ROOT / "analysis/out/ordinal_model.json"))
    args = ap.parse_args()
    meta, units, stimuli = A.load(False)
    res = {"status": "POST-HOC; exploratory; no new judge calls", "results": []}
    for field in args.fields.split(","):
        for free in (False, True):
            r = analyse_field(field, stimuli, args.boot if not free else 0, free)
            res["results"].append(r)
            print(json.dumps({k: v for k, v in r.items() if k != "beta"}, indent=1))
    Path(args.out).write_text(json.dumps(res, indent=1))
    print("wrote", args.out)


if __name__ == "__main__":
    main()
