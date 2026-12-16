# Second-judge extension: GPT-5.6 Sol under the stated-profile manipulation

Written 2026-12-10, before any GPT-5.6 Sol call on a study stimulus. It does not
change the original pre-registration (`protocol/PREREGISTRATION.md`, tag
`prereg-final-2026-08-10`) or the Claude Opus 4.8 results.

## 1. Questions

In the original audit, the one nominally significant per-field gap (productive
struggle, weak stratum) came from stimuli whose low pole was at the scale floor in
every arm. Under a common severity shift, a field's observed gap is
`PAG = (kappa_H - kappa_L) * delta`, so its sign depends on which pole the scale
bounds attenuate more, not only on a change in preference. Two questions, for a
second judge given the same stimuli, prompts and profiles:

1. Does the stated profile move this judge's ratings?
2. Where both poles move in the same direction, does the sign of each field's gap
   follow which pole is pinned on more stimuli in the no-profile arm, as the
   clipping model predicts?

## 2. Relation to the companion study

The companion study (`conv-vs-ped-tutor`) used GPT-5.6 Sol as a judge without
profiles and collected human ratings. None of those ratings are used here: every
rating comes from new calls, and the §6 predictions use only this extension's
no-profile arm.

## 3. Materials

- Stimuli: `corpus/stimuli.jsonl` (55 stimuli, 30 weak and 25 strong, 23 source runs).
- Profiles: `profiles/profiles.yaml`.
- Prompts: `judging/profile_judge.py` (`build_system`, `build_user`), the same text as
  the Claude Opus 4.8 request for each (stimulus, arm, pole).
- Parser and aggregation: `vendor/analysis/judge_pedagogy.py`
  (`parse_pedagogy_scores`, `aggregate_reps`).

## 4. Judge and transport

- OpenAI API (`https://api.openai.com/v1`), Chat Completions.
- Model `gpt-5.6-sol`; a response whose returned model does not start with
  `gpt-5.6-sol` stops the run.
- `reasoning_effort = "medium"`, `max_completion_tokens = 2048`, temperature
  omitted, no seed, one completion per request.
- One system message (the original system prompt) and one user message.
- Preflight: two calls on a dialogue that is not a study stimulus, checking the
  model, the request fields, the finish reason and the parser. If the preflight leads
  to a change in a request field, the change is recorded in
  `protocol/decisions-log.md` before the freeze.

## 5. Design and run sequence

55 stimuli x 3 arms (D, P_nov, P_adv) x 2 poles x 3 repetitions = 990 accepted
ratings, in two stages.

1. **Freeze.** `run_sol.py --freeze` records SHA-256 hashes of this plan, the
   scripts and the inputs in `results/freeze_manifest.json`; live stages stop if any
   of them changes. `analyze_sol.py` is written after the freeze and must implement
   §6.1 and §6.2 as stated here; any difference is a deviation.
2. **Stage D.** The 330 no-profile calls, in a seeded random order
   (`SCHEDULE_SEED = 20261210`).
3. **Registration.** `register_predictions.py` computes the §6.2 pinning counts from
   stage D only and writes `results/predictions.json` and `results/registration.json`
   (with its SHA-256 and UTC time) before any profile call.
4. **Stage profile.** The 660 P_nov and P_adv calls, in a seeded random order. The
   runner refuses this stage without a matching registration.

A rating is accepted when the parser returns `overall`, as in the original run. A
failed repetition is retried, up to six attempts. Every attempt, valid or not, is
logged with its response id, returned model, finish reason, usage and UTC time. A unit
is complete with three accepted ratings. Spending is capped at USD 80 (expected about
USD 10).

## 6. Analysis

### 6.1 The original registered analysis

`analyze_sol.py` applies `build_deltas` and `analyze` from `analysis/analyze.py` to
this judge's per-unit means: the four-cell table, the primary `PAG_weak` on the
overall rating, `PAG_strong`, movement from D, the pure profile effects on each pole,
the all-corpus re-estimate, the per-field gaps and the evidence-strength correlation.
Inference uses source-run means, the exact signed-rank test and BCa intervals, as in
the original study. p-values are nominal.

### 6.2 The pinning-sign prediction (confirmatory)

For each of the five ratings (overall and the four sub-scores) and each stratum, from
stage D only:

- A pole is **pinned** when all three of its D-arm ratings are at its bound: 5 for
  the high pole, 1 for the low pole.
- Each stimulus is **floor-only** (low pinned, high not), **ceiling-only** (high
  pinned, low not), **both** or **neither**; `n_F` and `n_C` count floor-only and
  ceiling-only stimuli.

After stage profile, `a_H` and `a_L` are the means over source-run means of
`S(R_j | P_adv) - S(R_j | P_nov)` for that rating, and `PAG = a_L - a_H` is the same
mean of the per-stimulus gap.

**Prediction.** When `a_H` and `a_L` are both nonzero with a common sign `s` and
`n_C != n_F`, the pole pinned on more stimuli shows the smaller mean shift
(`|a_H| < |a_L|` if `n_C > n_F`, `|a_L| < |a_H|` if `n_F > n_C`); equivalently,
`sign(PAG) = s * sign(n_C - n_F)`.

If `a_H` and `a_L` differ in sign or one is zero, the prediction does not apply, and
this is reported. The weak stratum (that of the original primary endpoint) is
primary; the strong stratum is secondary. Because the five ratings are correlated,
the number of matching fields is reported descriptively, with each field's `a_H`,
`a_L`, `PAG` and counts, and without a significance test.

### 6.3 Exploratory analyses, reported as such

- Gap means by pinning class (floor-only, ceiling-only, both, neither), as in
  `analysis/pinning_split.py`.
- The approximation `PAG ~ s * m * (n_C - n_F) / n`, with `m` the mean shift of
  unpinned poles.
- The ordered-probit model of `analysis/ordinal_model.py`, refitted to this judge.
- Pinning counts of the two judges on the same 55 stimuli. No agreement statistics
  between the judges are computed.

## 7. Deviations

Departures from this plan are recorded with their date in
`protocol/decisions-log.md` and reported.
