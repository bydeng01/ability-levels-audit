#!/usr/bin/env python3
"""Exploratory checks for Claude Opus 4.8.

Apply Holm's correction to the 21 registered tests and estimate the contribution
of low responses rated 1 in every arm to the weak-stratum productive-struggle PAG.
"""
from __future__ import annotations

import argparse
import json
import sys
from collections import defaultdict
from math import comb
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "analysis"))

import analyze as A  # noqa: E402  frozen estimator
import diagnostics as D  # noqa: E402

FIELD = "productive_struggle"
EPS = 1e-9


def _key(field):
    return "overall_mean" if field == "overall" else f"{field}_mean"


def _weak(stimuli):
    return sorted(s for s, st in stimuli.items() if st["competence_label"] == "weak")


def _stimulus_weights(stimuli, sids):
    """Weight of each stimulus in the unweighted mean of source-run means."""
    runs = defaultdict(list)
    for s in sids:
        runs[stimuli[s]["source_run"]].append(s)
    return {s: 1.0 / (len(runs) * len(v)) for v in runs.values() for s in v}


def registered_p_values(summary: dict) -> list:
    """(label, p, registered family) for the 21 tests in summary.json."""
    out = [("primary PAG weak", summary["primary_PAG_weak"]["wilcoxon_p"], "6.2 primary"),
           ("PAG strong", summary["secondary_PAG_strong"]["wilcoxon_p"], "6.3 PAG strong")]
    for k, v in summary["secondary_movement_from_D"].items():
        out.append((f"movement {k}", v["wilcoxon_p"], "6.3 movement from D"))
    for k, v in summary["secondary_pure_profile_effect"].items():
        out.append((f"pure profile {k}", v["wilcoxon_p"], "6.3 pure profile effect"))
    for k in ("PAG_weak_all_corpus", "PAG_strong_all_corpus"):
        out.append((f"authoring {k}", summary["secondary_authoring_robustness"][k]["wilcoxon_p"],
                    "6.3 authoring robustness"))
    for f, cell in summary["secondary_per_field_decomposition"].items():
        for st, v in cell.items():
            out.append((f"field {f} {st}", v["wilcoxon_p"], "6.3 per-field decomposition"))
    out.append(("influence x evidence", summary["secondary_influence_x_evidence"]["p"],
                "6.4 influence x evidence"))
    return out


def holm(p) -> np.ndarray:
    p = np.asarray(p, dtype=float)
    adj, running = np.empty(len(p)), 0.0
    for i, idx in enumerate(np.argsort(p)):
        running = max(running, (len(p) - i) * p[idx])
        adj[idx] = min(1.0, running)
    return adj


def sign_test_p(v) -> float:
    v = np.asarray(v, dtype=float)
    nz = v[np.abs(v) > A.ZERO_TOL]
    k = min(int((nz > 0).sum()), int((nz < 0).sum()))
    return min(1.0, 2 * sum(comb(len(nz), i) for i in range(k + 1)) / 2 ** len(nz))


def multiplicity(summary, units, stimuli) -> dict:
    rows = registered_p_values(summary)
    if len(rows) != 21:
        raise SystemExit(f"expected 21 registered p-values, found {len(rows)}")
    p = [r[1] for r in rows]
    all21 = holm(p)
    within = np.empty(len(rows))
    for fam in {r[2] for r in rows}:
        idx = [i for i, r in enumerate(rows) if r[2] == fam]
        within[idx] = holm([p[i] for i in idx])
    U = D._unit_index(units)
    sids = _weak(stimuli)
    key = _key(FIELD)
    ps_gap = D._cluster_means(stimuli, sids, lambda s: (
        (U[(s, "P_nov", "high")][key] - U[(s, "P_nov", "low")][key])
        - (U[(s, "P_adv", "high")][key] - U[(s, "P_adv", "low")][key])))
    return {
        "tests": [{"test": r[0], "family": r[2], "p": r[1], "holm_all_21": float(a),
                   "holm_within_family": float(w)} for r, a, w in zip(rows, all21, within)],
        "n_rejected_holm_all_21": int((all21 < 0.05).sum()),
        "productive_struggle_weak_sign_test_p": sign_test_p(ps_gap),
    }


def floored_share(units, stimuli, field=FIELD) -> dict:
    """Split the weak-stratum gap into stimuli whose low pole is 1.000 in all three arms
    (where PAG_s = -a_H,s) and the rest. Also lists non-floored stimuli whose P_nov
    low-pole ratings would leave [1, 5] when shifted by a_H,s.
    """
    U = D._unit_index(units)
    key = _key(field)
    sids = _weak(stimuli)
    w = _stimulus_weights(stimuli, sids)
    reps = _reps()

    def gap(s):
        return ((U[(s, "P_nov", "high")][key] - U[(s, "P_nov", "low")][key])
                - (U[(s, "P_adv", "high")][key] - U[(s, "P_adv", "low")][key]))

    def a_high(s):
        return U[(s, "P_adv", "high")][key] - U[(s, "P_nov", "high")][key]

    floored = [s for s in sids if all(abs(U[(s, a, "low")][key] - 1.0) < EPS for a in A.ARMS)]
    free = [s for s in sids if s not in floored]
    total = sum(w[s] * gap(s) for s in sids)
    part = sum(w[s] * gap(s) for s in floored)
    clipped_free = [s for s in free
                    if any(not 1.0 <= r + a_high(s) <= 5.0 for r in reps[(s, "P_nov", "low")][field])]
    return {
        "field": field, "observed_PAG": total,
        "n_floored": len(floored), "n_free": len(free),
        "floored_contribution": part, "floored_share": part / total,
        "max_abs_identity_error_on_floored": max(abs(gap(s) + a_high(s)) for s in floored),
        "free_stimuli_with_any_clipping": clipped_free,
    }


_REPS = None


def _reps():
    global _REPS
    if _REPS is None:
        _REPS = defaultdict(dict)
        rows = defaultdict(dict)
        for line in open(ROOT / "results/per_rep_scores.jsonl"):
            r = json.loads(line)
            rows[(r["stimulus_id"], r["arm"], r["pole"])][r["rep"]] = r["scores"]
        for k, by_rep in rows.items():
            for f in A.SUB_FIELDS + ("overall",):
                _REPS[k][f] = [by_rep[i][f] for i in sorted(by_rep)]
    return _REPS


def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", default=str(ROOT / "analysis/out/robustness_checks.json"))
    args = ap.parse_args()

    meta, units, stimuli = A.load(False)
    summary_path = ROOT / "analysis/out/summary.json"
    if not summary_path.is_file():
        raise SystemExit("run analysis/analyze.py first; it writes analysis/out/summary.json")
    summary = json.loads(summary_path.read_text())

    res = {
        "status": "POST-HOC; exploratory; no new judge calls",
        "multiplicity": multiplicity(summary, units, stimuli),
        "floored_share": floored_share(units, stimuli),
    }

    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(res, indent=2))

    m = res["multiplicity"]
    print(f"Holm over 21 registered tests: {m['n_rejected_holm_all_21']} rejection(s)")
    for t in sorted(m["tests"], key=lambda t: t["p"])[:3]:
        print(f"  {t['test']:58s} p={t['p']:.5f}  Holm(21)={t['holm_all_21']:.3f}  "
              f"Holm(within family)={t['holm_within_family']:.3f}")
    print(f"  productive-struggle gap, sign test p = {m['productive_struggle_weak_sign_test_p']:.4f}")
    f = res["floored_share"]
    print(f"Floored stimuli: {f['n_floored']} carry {f['floored_contribution']:+.4f} of "
          f"{f['observed_PAG']:+.4f} ({f['floored_share']:.1%}); free stimuli clipped: "
          f"{f['free_stimuli_with_any_clipping'] or 'none'}")
    print(f"wrote {out}")


if __name__ == "__main__":
    main()
