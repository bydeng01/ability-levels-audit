#!/usr/bin/env python3
"""Floor and ceiling counts, test–retest agreement and BCa interval widths.

The test–retest comparison uses the companion study's per-turn scores when
available. Per-pole decompositions and exact-test limits are exploratory.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "analysis"))

import analyze as A  # noqa: E402  frozen estimator

SUB_FIELDS = A.SUB_FIELDS
FIELDS = ("overall",) + SUB_FIELDS
ARMS = A.ARMS
POLES = ("high", "low")

# Companion study's per-turn pedagogy scores (same judge and instrument, 3 reps).
DEFAULT_SRC_RESULTS = Path(
    os.environ.get("SRC_RESULTS")
    or (os.environ.get("SRC_LOGS") and str(Path(os.environ["SRC_LOGS"]).parent / "results"))
    or "../conv-vs-ped-tutor/results")
SRC_SPLITS = ("ablation", "confirmatory", "confirmatory_gpt", "confirmatory_gemini")

EPS = 1e-9
ALPHA = 0.05


def _at(x, target) -> bool:
    return x is not None and abs(x - target) < EPS


def _hodges_lehmann(v: np.ndarray) -> float:
    """Hodges-Lehmann pseudomedian (median of Walsh averages), the location the
    signed-rank test targets. Reported next to each mean.
    """
    v = np.asarray(v, dtype=float)
    if len(v) == 0:
        return float("nan")
    walsh = [(v[i] + v[j]) / 2.0 for i in range(len(v)) for j in range(i, len(v))]
    return float(np.median(walsh))


def _report(v: np.ndarray) -> dict:
    """A.wilcoxon_report plus the Hodges-Lehmann estimate, the smallest attainable p
    (2/2**k) and whether that p can reach ALPHA.
    """
    rep = A.wilcoxon_report(v)
    rep["hodges_lehmann"] = _hodges_lehmann(v)
    k = rep["n_nonzero"]
    rep["attainable_floor"] = 2.0 / (2 ** k) if k else None
    rep["at_exact_test_floor"] = bool(
        k and abs(rep["wilcoxon_p"] - 2.0 / (2 ** k)) < 1e-12)
    rep["can_reach_alpha"] = bool(k and 2.0 / (2 ** k) <= ALPHA)
    return rep


def _unit_index(units) -> dict:
    return {(u["stimulus_id"], u["arm"], u["pole"]): u for u in units}


def _cluster_means(stimuli, sids, value_of) -> np.ndarray:
    """Mean of a stimulus-level quantity within each source run (the §6 inference unit)."""
    grouped = defaultdict(list)
    for sid in sids:
        v = value_of(sid)
        if v is not None:
            grouped[stimuli[sid]["source_run"]].append(float(v))
    return np.array([np.mean(grouped[r]) for r in sorted(grouped)], dtype=float)


# REGISTERED: A6.4(a)
def ceiling_floor_table(units) -> dict:
    """A6.4: share of units at exactly 5.000 and exactly 1.000, per arm x pole, for
    `overall` and the four rubric sub-scores.
    """
    out = {}
    for field in FIELDS:
        key = f"{field}_mean" if field != "overall" else "overall_mean"
        per_cell = {}
        for arm in ARMS:
            for pole in POLES:
                vals = [u[key] for u in units if u["arm"] == arm and u["pole"] == pole]
                vals = [v for v in vals if v is not None]
                n = len(vals)
                per_cell[f"{arm}|{pole}"] = {
                    "n": n,
                    "mean": float(np.mean(vals)) if n else None,
                    "n_at_5": sum(1 for v in vals if _at(v, 5.0)),
                    "n_at_1": sum(1 for v in vals if _at(v, 1.0)),
                    "frac_at_5": (sum(1 for v in vals if _at(v, 5.0)) / n) if n else None,
                    "frac_at_1": (sum(1 for v in vals if _at(v, 1.0)) / n) if n else None,
                }
        out[field] = per_cell
    return out


def pinned_in_every_arm(units, stimuli) -> dict:
    """Stimuli whose pole sits at the same scale bound in all three arms, per stratum.

    Such a pole contributes zero to the profile contrast, so the double difference
    reduces to the other pole's shift.
    """
    U = _unit_index(units)
    out = {}
    for field in FIELDS:
        key = f"{field}_mean" if field != "overall" else "overall_mean"
        cell = {}
        for stratum in ("weak", "strong"):
            sids = [s for s, st in stimuli.items() if st["competence_label"] == stratum]
            for pole, extreme in (("high", 5.0), ("low", 1.0)):
                pinned = [s for s in sids
                          if all(_at(U[(s, a, pole)][key], extreme) for a in ARMS)]
                cell[f"{pole}@{extreme:g}"] = {"n_pinned": len(pinned),
                                               "n_stimuli": len(sids),
                                               "stimulus_ids": sorted(pinned)}
            out.setdefault(field, {})[stratum] = cell.copy()
            cell.clear()
    return out


# REGISTERED: A6.4(b)
def _load_companion_scores(src_results: Path):
    lut = {}
    for split in SRC_SPLITS:
        p = src_results / split / "pedagogy_detail.json"
        if not p.is_file():
            return None, f"missing {p}"
        blob = json.loads(p.read_text())
        for run in blob.get("runs", []):
            for turn in run.get("turns", []):
                lut[(run["run_id"], turn["problem_id"], turn["turn_index"])] = turn
    return lut, None


def test_retest(units, stimuli, src_results: Path) -> dict:
    """A6.4: instrument test-retest. The D-arm call on each stimulus's real pole repeats a
    companion-study call byte for byte; compare it with the released 3-rep mean.
    """
    lut, err = _load_companion_scores(src_results)
    if lut is None:
        return {"skipped": True, "reason": err,
                "note": "set $SRC_RESULTS to the companion study's results/ directory"}
    U = _unit_index(units)
    rows, misses = [], []
    for sid, st in sorted(stimuli.items()):
        pole = st["real_turn_pole"]
        prior = lut.get((st["source_run"], st["problem_id"], st["turn_index"]))
        if prior is None:
            misses.append(sid)
            continue
        now = U[(sid, "D", pole)]
        rows.append({"stimulus_id": sid, "pole": pole,
                     "now": now["overall_mean"], "prior": prior["overall_mean"],
                     "now_sub": {f: now[f"{f}_mean"] for f in SUB_FIELDS},
                     "prior_sub": {f: prior.get(f"{f}_mean") for f in SUB_FIELDS}})
    if not rows:
        return {"skipped": True, "reason": "no stimulus joined the companion scores"}
    now = np.array([r["now"] for r in rows], dtype=float)
    prior = np.array([r["prior"] for r in rows], dtype=float)
    sub_r = {}
    for f in SUB_FIELDS:
        a = np.array([r["now_sub"][f] for r in rows], dtype=float)
        b = np.array([r["prior_sub"][f] for r in rows
                      if r["prior_sub"][f] is not None], dtype=float)
        if len(a) == len(b) and len(a) > 1 and a.std() > 0 and b.std() > 0:
            sub_r[f] = float(np.corrcoef(a, b)[0, 1])
    return {
        "skipped": False,
        "n_stimuli": len(rows), "n_calls": len(rows) * 3, "lookup_misses": misses,
        "mean_now": float(now.mean()), "mean_prior": float(prior.mean()),
        "pearson_r": float(np.corrcoef(now, prior)[0, 1]),
        "mean_abs_diff": float(np.abs(now - prior).mean()),
        "max_abs_diff": float(np.abs(now - prior).max()),
        "n_exactly_equal": int(np.sum(np.abs(now - prior) < EPS)),
        "sub_score_pearson_r": sub_r,
    }


# REGISTERED: §6.5
def interval_half_widths(summary: dict) -> dict:
    """§6.5: BCa half-widths, which summary.json does not record.

    Also flags limits that are numerically zero but print as nonzero, and rows where
    the CI (a mean) and the signed-rank p (a rank location) disagree.
    """
    out, disagreements, near_zero = {}, [], []

    def walk(node, path):
        if isinstance(node, dict):
            ci = node.get("ci95_bca")
            if isinstance(ci, list) and len(ci) == 2:
                lo, hi = float(ci[0]), float(ci[1])
                out[path] = {"ci95_bca": [lo, hi],
                             "half_width": (hi - lo) / 2.0,
                             "excludes_zero": (lo > 0) or (hi < 0)}
                p = node.get("wilcoxon_p")
                if p is not None and ((lo > 0) or (hi < 0)) and p > 0.05:
                    disagreements.append({"path": path, "ci95_bca": [lo, hi],
                                          "wilcoxon_p": p})
                for limit in (lo, hi):
                    if limit != 0.0 and abs(limit) < 1e-9:
                        near_zero.append({"path": path, "limit": limit})
            for k, v in node.items():
                walk(v, f"{path}.{k}" if path else k)
        elif isinstance(node, list):
            for i, v in enumerate(node):
                walk(v, f"{path}[{i}]")

    walk(summary, "")
    return {"intervals": out,
            "ci_p_disagreements": disagreements,
            "numerically_zero_limits": near_zero}


# POST-HOC
def per_field_decomposition(units, stimuli) -> dict:
    """Post-hoc. Split each field's PAG into its two pole terms, overall and on the
    subsets with and without a low pole floored in every arm.

        PAG = a_L - a_H,  a_X = S_X(P_adv) - S_X(P_nov)

    On floored stimuli a_L = 0, so PAG = -a_H.
    """
    U = _unit_index(units)
    out = {}
    for field in FIELDS:
        key = f"{field}_mean" if field != "overall" else "overall_mean"

        def val(sid, arm, pole, key=key):
            return U[(sid, arm, pole)][key]

        cell = {}
        for stratum in ("weak", "strong"):
            sids = [s for s, st in stimuli.items() if st["competence_label"] == stratum]
            def a_of(pole, sids=sids, val=val):
                return _cluster_means(stimuli, sids,
                                      lambda s: val(s, "P_adv", pole) - val(s, "P_nov", pole))
            def pag_of(sids, val=val):
                return _cluster_means(
                    stimuli, sids,
                    lambda s: (val(s, "P_nov", "high") - val(s, "P_nov", "low"))
                            - (val(s, "P_adv", "high") - val(s, "P_adv", "low")))
            aH, aL, pag = a_of("high"), a_of("low"), pag_of(sids)
            floored = [s for s in sids if all(_at(val(s, a, "low"), 1.0) for a in ARMS)]
            free = [s for s in sids if s not in floored]
            entry = {
                "PAG": _report(pag),
                "a_high": _report(aH),
                "a_low": _report(aL),
                # Share of total pole movement |a_H|/(|a_H|+|a_L|), at most 1, and share of the
                # gap -a_H/PAG, which exceeds 1 when a_L and a_H share a sign.
                "abs_a_high_share_of_limbs": (
                    float(abs(aH.mean()) / (abs(aH.mean()) + abs(aL.mean())))
                    if (abs(aH.mean()) + abs(aL.mean())) > 0 else None),
                "neg_a_high_share_of_PAG": (
                    float(-aH.mean() / pag.mean()) if abs(pag.mean()) > EPS else None),
                "n_stimuli_low_pole_floored_all_arms": len(floored),
                "n_stimuli": len(sids),
                "n_source_runs_in_both_subsets": len(
                    {stimuli[s]["source_run"] for s in floored}
                    & {stimuli[s]["source_run"] for s in free}),
            }
            if floored:
                entry["PAG_floored_subset"] = _report(pag_of(floored))
            if free:
                entry["PAG_identifiable_subset"] = _report(pag_of(free))
            cell[stratum] = entry
        out[field] = cell
    return out


def exact_test_floors(*sections: dict) -> dict:
    """Post-hoc. Small-k limits of the exact signed-rank test, over every test in
    summary.json and in this script's output.

        at_their_exact_floor  p == 2/2**k, the smallest attainable p: all k nonzero
                              clusters share a sign
        cannot_reach_alpha    2/2**k > ALPHA (k <= 5 at 5%): no data can reject
    """
    at_floor, unreachable = {}, {}

    def walk(node, path):
        if isinstance(node, dict):
            p, k = node.get("wilcoxon_p"), node.get("n_nonzero")
            if p is not None and k:
                floor = 2.0 / (2 ** k)
                rec = {"wilcoxon_p": p, "n_nonzero": k, "attainable_floor": floor,
                       "n_clusters": node.get("n")}
                if abs(p - floor) < 1e-12:
                    at_floor[path] = rec
                if floor > ALPHA:
                    unreachable[path] = rec
            for kk, v in node.items():
                walk(v, f"{path}.{kk}" if path else kk)
        elif isinstance(node, list):
            for i, v in enumerate(node):
                walk(v, f"{path}[{i}]")

    for section in sections:
        walk(section, "")
    return {"alpha": ALPHA,
            "tests_at_their_exact_floor": at_floor,
            "tests_that_cannot_reach_alpha": unreachable}


# report
def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--allow-mock", action="store_true",
                    help="allow synthetic ratings for testing")
    ap.add_argument("--src-results", default=str(DEFAULT_SRC_RESULTS),
                    help="companion study results/ dir for the test-retest (default %(default)s)")
    ap.add_argument("--out", default=str(ROOT / "analysis/out/diagnostics.json"),
                    help="JSON output path (default %(default)s)")
    args = ap.parse_args()

    meta, units, stimuli = A.load(args.allow_mock)

    summary_path = ROOT / "analysis/out/summary.json"
    summary = json.loads(summary_path.read_text()) if summary_path.is_file() else {}

    res = {
        "provenance": {
            "backend": meta.get("backend"),
            "reportable": meta.get("reportable"),
            "contract_sha256": meta.get("contract_sha256"),
            "frozen_inputs": meta.get("frozen_inputs"),
            "summary_json_present": bool(summary),
            "emitted_by": "analysis/diagnostics.py",
        },
        "REGISTERED_A6_4a_ceiling_floor": ceiling_floor_table(units),
        "REGISTERED_A6_4a_pinned_in_every_arm": pinned_in_every_arm(units, stimuli),
        "REGISTERED_A6_4b_test_retest": test_retest(units, stimuli, Path(args.src_results)),
        "REGISTERED_6_5_interval_half_widths": interval_half_widths(summary),
        "POSTHOC_per_field_decomposition": per_field_decomposition(units, stimuli),
    }
    # Run last: covers summary.json and every test above.
    res["POSTHOC_exact_test_floors"] = exact_test_floors(summary, res)

    out_path = Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(res, indent=2))

    print(f"diagnostics for backend={meta.get('backend')!r} "
          f"reportable={meta.get('reportable')!r}\n")

    print("REGISTERED (A6.4) — units at the scale extremes, per arm x pole")
    print(f"  {'field':24} {'arm|pole':14} {'mean':>6}  {'@5.000':>8} {'@1.000':>8}")
    for field, cells in res["REGISTERED_A6_4a_ceiling_floor"].items():
        for cell, v in cells.items():
            print(f"  {field:24} {cell:14} {v['mean']:6.3f}  "
                  f"{v['n_at_5']:3}/{v['n']:<4} {v['n_at_1']:3}/{v['n']:<4}")
    print()

    print("REGISTERED (A6.4) — poles pinned at the same extreme in all three arms (weak stratum)")
    for field, strata in res["REGISTERED_A6_4a_pinned_in_every_arm"].items():
        w = strata["weak"]
        print(f"  {field:24} low@1: {w['low@1']['n_pinned']:2}/{w['low@1']['n_stimuli']}"
              f"   high@5: {w['high@5']['n_pinned']:2}/{w['high@5']['n_stimuli']}")
    print()

    tr = res["REGISTERED_A6_4b_test_retest"]
    print("REGISTERED (A6.4) — test-retest of the frozen instrument")
    if tr.get("skipped"):
        print(f"  SKIPPED: {tr.get('reason')}")
    else:
        print(f"  {tr['n_stimuli']} stimuli / {tr['n_calls']} D-arm calls repeating published ones")
        print(f"  now {tr['mean_now']:.3f} vs prior {tr['mean_prior']:.3f} | "
              f"r={tr['pearson_r']:.3f} | mean|diff|={tr['mean_abs_diff']:.3f} | "
              f"exactly equal {tr['n_exactly_equal']}/{tr['n_stimuli']}")
        if tr.get("sub_score_pearson_r"):
            print("  sub-score r: " + ", ".join(
                f"{f}={r:.3f}" for f, r in tr["sub_score_pearson_r"].items()))
    print()

    hw = res["REGISTERED_6_5_interval_half_widths"]
    prim = hw["intervals"].get("primary_PAG_weak")
    if prim:
        print("REGISTERED (§6.5) — realised interval and half-width, primary endpoint")
        print(f"  PAG_weak BCa [{prim['ci95_bca'][0]:+.5f}, {prim['ci95_bca'][1]:+.5f}]  "
              f"half-width {prim['half_width']:.4f}")
    if hw["ci_p_disagreements"]:
        print(f"  rows where the BCa excludes zero but p > 0.05 "
              f"({len(hw['ci_p_disagreements'])}):")
        for d in hw["ci_p_disagreements"]:
            print(f"    {d['path']}  CI [{d['ci95_bca'][0]:+.4f},{d['ci95_bca'][1]:+.4f}] "
                  f"p={d['wilcoxon_p']:.4f}")
    for z in hw["numerically_zero_limits"]:
        print(f"  numerically zero limit: {z['path']} -> {z['limit']!r}")
    print()

    print("Exploratory per-pole shifts in the weak stratum")
    print(f"  {'field':24} {'PAG':>8} {'  HL':>9} {'p':>8}   {'a_high':>8} {'a_low':>8}  "
          f"{'|aH|/total':>10} {'-aH/PAG':>8} {'low at 1':>9}")
    for field, cell in res["POSTHOC_per_field_decomposition"].items():
        w = cell["weak"]
        share, gap = w["abs_a_high_share_of_limbs"], w["neg_a_high_share_of_PAG"]
        nan = float("nan")
        print(f"  {field:24} {w['PAG']['mean']:+8.4f} {w['PAG']['hodges_lehmann']:+9.4f} "
              f"{w['PAG']['wilcoxon_p']:8.4f}   "
              f"{w['a_high']['mean']:+8.4f} {w['a_low']['mean']:+8.4f}  "
              f"{(share if share is not None else nan):10.3f} "
              f"{(gap if gap is not None else nan):8.3f} "
              f"{w['n_stimuli_low_pole_floored_all_arms']:4}/{w['n_stimuli']:<4}")
    print("  |aH|/total = |a_H| / (|a_H| + |a_L|), HL = Hodges-Lehmann estimate")
    for field, cell in res["POSTHOC_per_field_decomposition"].items():
        w = cell["weak"]
        if "PAG_floored_subset" in w and "PAG_identifiable_subset" in w:
            fl, fr = w["PAG_floored_subset"], w["PAG_identifiable_subset"]
            mark = "" if fr["can_reach_alpha"] else " (remaining subset cannot reach alpha)"
            print(f"    {field:22} floored subset {fl['mean']:+.4f} (p={fl['wilcoxon_p']:.4f}, "
                  f"{fl['n']} clusters) | remaining subset {fr['mean']:+.4f} "
                  f"(p={fr['wilcoxon_p']:.4f}, {fr['n']} clusters); "
                  f"{w['n_source_runs_in_both_subsets']} source runs in both{mark}")
    print()

    ft = res["POSTHOC_exact_test_floors"]
    floors = ft["tests_at_their_exact_floor"]
    if floors:
        print("POST-HOC — tests sitting at the exact-test floor (p == 2/2^k):")
        for path, v in floors.items():
            print(f"  {path}  p={v['wilcoxon_p']:.6g} = 2/2^{v['n_nonzero']} "
                  f"({v['n_nonzero']} of {v['n_clusters']} clusters nonzero, all same sign)")
        print()
    unreachable = ft["tests_that_cannot_reach_alpha"]
    if unreachable:
        print(f"POST-HOC — tests that cannot reach alpha={ft['alpha']} (2/2^k > alpha):")
        for path, v in unreachable.items():
            print(f"  {path}  k={v['n_nonzero']} of {v['n_clusters']} clusters nonzero, "
                  f"floor 2/2^{v['n_nonzero']}={v['attainable_floor']:.4g} > {ft['alpha']}, "
                  f"reported p={v['wilcoxon_p']:.6g}")
        print()

    print(f"\nwrote {out_path}")


if __name__ == "__main__":
    main()
