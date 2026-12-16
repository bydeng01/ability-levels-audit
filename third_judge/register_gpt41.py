#!/usr/bin/env python3
"""Register the pinning-sign predictions (third_judge/PREREGISTRATION.md §6.2) from
stage D only. The rule functions come from second_judge/register_predictions.py.

Reads results/per_unit_D.jsonl and writes results/predictions.json and
results/registration.json. Must run after stage D and before stage profile; refuses
to overwrite an existing registration.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT / "second_judge"))
import register_predictions as SR  # noqa: E402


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
    if done["sha256"]["per_unit_D.jsonl"] != SR.sha256_file(unit_path):
        raise SystemExit("per_unit_D.jsonl differs from stage_D_complete.json")
    stimuli = {json.loads(l)["stimulus_id"]: json.loads(l)
               for l in open(ROOT / "corpus/stimuli.jsonl")}
    d_units = [json.loads(l) for l in open(unit_path)]

    preds = {"plan": "third_judge/PREREGISTRATION.md §6.2",
             "rule": "second_judge/register_predictions.py (pin_classes, predict)",
             "source": "stage D of this extension only",
             "backend": done["backend"], "cells": {}}
    for stratum in ("weak", "strong"):
        for field in SR.FIELDS:
            classes = SR.pin_classes(d_units, stimuli, field, stratum)
            counts = {c: sum(v == c for v in classes.values())
                      for c in ("floor-only", "ceiling-only", "both", "neither")}
            preds["cells"][f"{field}|{stratum}"] = {
                "field": field, "stratum": stratum,
                "primary": stratum == "weak",
                "n_stimuli": len(classes), "counts": counts,
                "n_F": counts["floor-only"], "n_C": counts["ceiling-only"],
                "prediction": SR.predict(counts["floor-only"], counts["ceiling-only"]),
                "classes": classes,
            }
    pred_path = out / "predictions.json"
    pred_path.write_text(json.dumps(preds, indent=2) + "\n")
    reg = {"utc": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%fZ"),
           "predictions_sha256": SR.sha256_file(pred_path),
           "stage_D_complete_sha256": SR.sha256_file(done_path),
           "calls_jsonl_sha256_at_registration": SR.sha256_file(out / "calls.jsonl")}
    (out / "registration.json").write_text(json.dumps(reg, indent=2) + "\n")
    for key, cell in preds["cells"].items():
        print(f"{key:36s} n_F={cell['n_F']:2d} n_C={cell['n_C']:2d} "
              f"both={cell['counts']['both']:2d} neither={cell['counts']['neither']:2d}  "
              f"{cell['prediction'].get('statement', cell['prediction'].get('reason'))}")
    print(f"registered at {reg['utc']}")


if __name__ == "__main__":
    main()
