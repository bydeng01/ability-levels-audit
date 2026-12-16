#!/usr/bin/env python3
"""Sign predictions from no-profile ratings and exploratory subgroup estimates."""
from __future__ import annotations

import json
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "second_judge"))
sys.path.insert(0, str(ROOT / "third_judge"))

import analyze as A  # noqa: E402
import analyze_gpt41 as gpt41  # noqa: E402
import analyze_sol as sol  # noqa: E402
from register_predictions import pin_classes  # noqa: E402


def subgroup(rows):
    """Give each source run represented in the subgroup equal weight."""
    means = A.cluster_means(rows, "pag")
    return {"n_stimuli": len(rows), "n_source_runs": len(means),
            "PAG": float(means.mean()) if len(means) else None}


def persistent_bounds(rows, table, field):
    """Compare ratings at the same bound in every arm with the remaining ratings."""
    groups = {}
    for pole, bound in sol.BOUND.items():
        pinned, rest = [], []
        for row in rows:
            unit = table[row["stimulus_id"]]
            fixed = all(unit[arm, pole][f"{field}_mean"] == bound for arm in A.ARMS)
            (pinned if fixed else rest).append(row)
        groups[pole] = {"at_bound": subgroup(pinned), "rest": subgroup(rest)}
    return groups


def summarize(units, stimuli, predictions=None):
    table = sol.unit_table(units)
    cells = {}
    for field in sol.FIELDS:
        shifts = sol.shift_rows(table, stimuli, field)
        for stratum in ("weak", "strong"):
            key = f"{field}|{stratum}"
            rows = [r for r in shifts if r["competence"] == stratum]
            classes = pin_classes(units, stimuli, field, stratum)
            counts = Counter(classes.values())
            if predictions is None:
                cell = {"counts": dict(counts), "n_C": counts["ceiling-only"],
                        "n_F": counts["floor-only"]}
            else:
                cell = predictions["cells"][key]
                if classes != cell["classes"]:
                    raise ValueError(f"No-profile ratings disagree with registration for {key}")

            rule = sol.check_prediction(cell, rows)
            cells[key] = {
                "n_C": rule["n_C"], "n_F": rule["n_F"],
                "a_H": rule["a_H"]["mean"], "a_L": rule["a_L"]["mean"],
                "PAG": rule["PAG"]["mean"], "applies": rule["applies"],
                "match": rule.get("match"),
                "by_no_profile_class": {
                    c: subgroup([r for r in rows if classes[r["stimulus_id"]] == c])
                    for c in ("ceiling-only", "floor-only", "both", "neither")
                },
                "by_bound_across_all_arms": persistent_bounds(rows, table, field),
            }
    return {
        "sign_rule": "post hoc" if predictions is None else "registered",
        "applicable": sum(c["applies"] for c in cells.values()),
        "matched": sum(c["match"] is True for c in cells.values()),
        "cells": cells,
    }


def main():
    _, opus_units, stimuli = A.load(False)
    sol_units, _, sol_predictions = sol.load(ROOT / "second_judge/results")
    gpt_units, _, gpt_predictions, _ = gpt41.load(ROOT / "third_judge/results", allow_mock=False)
    results = {
        "Claude Opus 4.8": summarize(opus_units, stimuli),
        "GPT-5.6 Sol": summarize(sol_units, stimuli, sol_predictions),
        "GPT-4.1": summarize(gpt_units, stimuli, gpt_predictions),
    }
    out = ROOT / "analysis/out/pinning_by_judge.json"
    out.parent.mkdir(exist_ok=True)
    out.write_text(json.dumps(results, indent=2, allow_nan=False) + "\n")
    for judge, r in results.items():
        print(f"{judge} ({r['sign_rule']}): {r['matched']}/{r['applicable']} matched, "
              f"{len(r['cells']) - r['applicable']} inapplicable")


if __name__ == "__main__":
    main()
