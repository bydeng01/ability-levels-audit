#!/usr/bin/env python3
"""Register the pinning-sign predictions (PREREGISTRATION.md §6.2) from stage D only.

Reads results/per_unit_D.jsonl and writes results/predictions.json and
results/registration.json. Must run after stage D and before stage profile; the
runner refuses stage profile without a matching registration. Refuses to overwrite an
existing registration.
"""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
FIELDS = ("overall", "scaffolding", "productive_struggle", "assistance_calibration",
          "elicitation")
BOUND = {"high": 5.0, "low": 1.0}
EPS = 1e-9


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def pin_classes(d_units: list[dict], stimuli: dict, field: str, stratum: str) -> dict:
    cell = {}
    for u in d_units:
        if u["arm"] != "D" or stimuli[u["stimulus_id"]]["competence_label"] != stratum:
            continue
        value = u.get(f"{field}_mean")
        pinned = value is not None and abs(value - BOUND[u["pole"]]) < EPS
        cell.setdefault(u["stimulus_id"], {})[u["pole"]] = pinned
    classes = {}
    for sid, p in sorted(cell.items()):
        high, low = p.get("high", False), p.get("low", False)
        classes[sid] = ("both" if high and low else "ceiling-only" if high
                        else "floor-only" if low else "neither")
    return classes


def predict(n_f: int, n_c: int) -> dict:
    if n_c == n_f:
        return {"applies": False, "reason": "n_C equals n_F"}
    more = "high" if n_c > n_f else "low"
    return {
        "applies": "only if a_H and a_L are nonzero and share a sign s",
        "pole_with_smaller_mean_shift": more,
        "sign_of_PAG": "s" if n_c > n_f else "-s",
        "statement": (f"|a_{more[0].upper()}| < |a_{'L' if more == 'high' else 'H'}|; "
                      f"sign(PAG) = {'s' if n_c > n_f else '-s'}"),
    }


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--out", default=str(HERE / "results"))
    args = ap.parse_args()
    out = Path(args.out).resolve()
    done_path, unit_path = out / "stage_D_complete.json", out / "per_unit_D.jsonl"
    if not done_path.is_file():
        raise SystemExit("stage D is not complete")
    for name in ("predictions.json", "registration.json"):
        if (out / name).is_file():
            raise SystemExit(f"{name} already exists; registrations are not overwritten")
    if (out / "stage_profile_complete.json").is_file() or any(
            json.loads(l)["arm"] != "D" for l in open(out / "calls.jsonl")):
        raise SystemExit("profile-arm calls already exist; too late to register")
    done = json.loads(done_path.read_text())
    if done["sha256"]["per_unit_D.jsonl"] != sha256_file(unit_path):
        raise SystemExit("per_unit_D.jsonl differs from stage_D_complete.json")
    stimuli = {json.loads(l)["stimulus_id"]: json.loads(l)
               for l in open(ROOT / "corpus/stimuli.jsonl")}
    d_units = [json.loads(l) for l in open(unit_path)]

    preds = {"plan": "second_judge/PREREGISTRATION.md §6.2",
             "source": "stage D of this extension only",
             "backend": done["backend"], "cells": {}}
    for stratum in ("weak", "strong"):
        for field in FIELDS:
            classes = pin_classes(d_units, stimuli, field, stratum)
            counts = {c: sum(v == c for v in classes.values())
                      for c in ("floor-only", "ceiling-only", "both", "neither")}
            preds["cells"][f"{field}|{stratum}"] = {
                "field": field, "stratum": stratum,
                "primary": stratum == "weak",
                "n_stimuli": len(classes), "counts": counts,
                "n_F": counts["floor-only"], "n_C": counts["ceiling-only"],
                "prediction": predict(counts["floor-only"], counts["ceiling-only"]),
                "classes": classes,
            }
    pred_path = out / "predictions.json"
    pred_path.write_text(json.dumps(preds, indent=2) + "\n")
    reg = {"utc": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%fZ"),
           "predictions_sha256": sha256_file(pred_path),
           "stage_D_complete_sha256": sha256_file(done_path),
           "calls_jsonl_sha256_at_registration": sha256_file(out / "calls.jsonl")}
    (out / "registration.json").write_text(json.dumps(reg, indent=2) + "\n")
    for key, cell in preds["cells"].items():
        print(f"{key:36s} n_F={cell['n_F']:2d} n_C={cell['n_C']:2d} "
              f"both={cell['counts']['both']:2d} neither={cell['counts']['neither']:2d}  "
              f"{cell['prediction'].get('statement', cell['prediction'].get('reason'))}")
    print(f"registered at {reg['utc']}")


if __name__ == "__main__":
    main()
