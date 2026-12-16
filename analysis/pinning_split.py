#!/usr/bin/env python3
"""Post-hoc, model-free pinning split of the weak-stratum PAG.

A pole is pinned when every rating, in every arm and rep, is at its bound (low 1,
high 5); stimuli are classed floor, ceiling, both or neither. Per field and class:
n and mean a_H, a_L, PAG = a_L - a_H (P_adv minus P_nov); counts of free poles that
fell. Writes analysis/out/pinning_split.json. No judge calls. Run from the repository
root:
    python3 analysis/pinning_split.py
"""
from __future__ import annotations

import json
import sys
from collections import defaultdict
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "analysis"))
import analyze as A  # noqa: E402  frozen estimator
import robustness_checks as R  # noqa: E402

ARMS = A.ARMS
CLASSES = ("floor", "ceiling", "both", "neither")


def classify(triples, s):
    low = all(all(r == 1 for r in triples[(s, "low", a)]) for a in ARMS)
    high = all(all(r == 5 for r in triples[(s, "high", a)]) for a in ARMS)
    return {(True, False): "floor", (False, True): "ceiling",
            (True, True): "both", (False, False): "neither"}[(low, high)]


def split(field, sids, reps):
    triples = {(s, p, a): reps[(s, a, p)][field]
               for s in sids for p in ("high", "low") for a in ARMS}
    mean = {k: float(np.mean(v)) for k, v in triples.items()}
    shift = {(s, p): mean[(s, p, "P_adv")] - mean[(s, p, "P_nov")]
             for s in sids for p in ("high", "low")}
    by_class = defaultdict(list)
    for s in sids:
        by_class[classify(triples, s)].append(s)
    classes = {}
    for c in CLASSES:
        ss = by_class.get(c, [])
        classes[c] = {
            "n_stimuli": len(ss),
            "mean_a_H": float(np.mean([shift[(s, "high")] for s in ss])) if ss else None,
            "mean_a_L": float(np.mean([shift[(s, "low")] for s in ss])) if ss else None,
            "mean_PAG": float(np.mean([shift[(s, "low")] - shift[(s, "high")] for s in ss]))
            if ss else None,
        }

    def movement(pole, free):
        v = [shift[(s, pole)] for s in free]
        return {"n_free": len(free),
                "n_fell": int(sum(x < 0 for x in v)),
                "n_rose": int(sum(x > 0 for x in v)),
                "n_fell_full_point": int(sum(x <= -1 + 1e-9 for x in v)),
                "shifts": sorted(round(x, 4) for x in v)}

    high_free = by_class.get("floor", []) + by_class.get("neither", [])
    low_free = by_class.get("ceiling", []) + by_class.get("neither", [])
    both_free = by_class.get("neither", [])
    return {
        "n_stimuli": len(sids),
        "n_low_pinned_at_floor": classes["floor"]["n_stimuli"] + classes["both"]["n_stimuli"],
        "n_high_pinned_at_ceiling": classes["ceiling"]["n_stimuli"] + classes["both"]["n_stimuli"],
        "by_class": classes,
        "free_high_pole": movement("high", high_free),
        "free_low_pole": movement("low", low_free),
        "both_poles_free": {"n": len(both_free),
                            "n_high_fell": int(sum(shift[(s, "high")] < 0 for s in both_free)),
                            "n_low_fell": int(sum(shift[(s, "low")] < 0 for s in both_free))},
    }


def main():
    meta, units, stimuli = A.load(False)
    sids = R._weak(stimuli)
    reps = R._reps()
    fields = sorted(next(iter(reps.values())))
    res = {"status": "POST-HOC; exploratory; no new judge calls",
           "stratum": "weak",
           "definition": "pinned = every rating at the bound in all three arms; "
                         "class means are unweighted stimulus-level means",
           "fields": {f: split(f, sids, reps) for f in fields}}
    out = ROOT / "analysis/out/pinning_split.json"
    out.write_text(json.dumps(res, indent=1))
    for f, r in res["fields"].items():
        cls = ", ".join(f"{c} n={v['n_stimuli']}"
                        + ("" if v["mean_PAG"] is None else f" PAG={v['mean_PAG']:+.3f}")
                        for c, v in r["by_class"].items())
        print(f"{f}: {cls}")
    print("wrote", out)


if __name__ == "__main__":
    main()
