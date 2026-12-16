# Third-judge extension: GPT-4.1 (2025-04-14 snapshot) under the stated-profile manipulation

Written 2026-12-10, before any GPT-4.1 call on a study stimulus. It does not change
the original pre-registration (`protocol/PREREGISTRATION.md`, tag
`prereg-final-2026-08-10`), the Claude Opus 4.8 results or the GPT-5.6 Sol extension
in `second_judge/`.

Before this plan was written, one probe call on the synthetic preflight dialogue of
`second_judge/run_sol.py` (not a study stimulus) checked that the snapshot returns
token log-probabilities. It did, with the top 20 alternatives per token and each
score digit as a separate token. The probe is not part of the data.

## 1. Questions

1. Does the stated profile move this judge's ratings?
2. Does the sign rule registered for GPT-5.6 Sol (`second_judge/PREREGISTRATION.md`
   §6.2) hold for a third judge: where both poles move in the same direction, does
   the sign of each field's gap follow which pole is pinned on more stimuli in the
   no-profile arm?
3. Where a pole's integer ratings sit at the scale bound, does the profile still move
   the judge's probability of leaving the bound? GPT-4.1 returns the probability of
   each candidate score, so a shift hidden at 1 or 5 can be read directly.

## 2. Relation to the companion study

No companion-study judge or human rating is used. Every rating comes from new calls,
and the §6.2 predictions use only this extension's no-profile arm.

## 3. Materials

- Stimuli: `corpus/stimuli.jsonl` (55 stimuli, 30 weak and 25 strong, 23 source runs).
- Profiles: `profiles/profiles.yaml`.
- Prompts: `judging/profile_judge.py` (`build_system`, `build_user`), the same text as
  the Claude Opus 4.8 and GPT-5.6 Sol requests for each unit.
- Parser and aggregation: `vendor/analysis/judge_pedagogy.py`
  (`parse_pedagogy_scores`, `aggregate_reps`).

## 4. Judge and transport

- OpenAI API (`https://api.openai.com/v1`), Chat Completions.
- Model `gpt-4.1-2025-04-14`; a response whose returned model is not exactly
  `gpt-4.1-2025-04-14` stops the run.
- Temperature omitted (API default 1), no seed, one completion per request, as in the
  Opus and Sol runs; `max_completion_tokens = 512`, the Opus run's limit.
- `logprobs = true`, `top_logprobs = 20`.
- One system message (the original system prompt) and one user message.
- Preflight: two calls on the synthetic dialogue, checking the returned model, the
  finish reason, the parser and the §6.3 extraction (all five fields extracted, digit
  mass at least 0.99). If the preflight leads to a change in a request field, the
  change is recorded in `protocol/decisions-log.md` before the freeze.

## 5. Design and run sequence

55 stimuli x 3 arms (D, P_nov, P_adv) x 2 poles x 3 repetitions = 990 accepted
ratings, in the same stages as the Sol run.

1. **Freeze.** `run_gpt41.py --freeze` records SHA-256 hashes of this plan, the
   scripts in `third_judge/`, the Sol and analysis modules they use and the inputs in
   `results/freeze_manifest.json`; live stages stop if any of them changes. The
   analysis script is among them, so it is fixed before the first study call.
2. **Stage D.** The 330 no-profile calls, in a seeded random order
   (`SCHEDULE_SEED = 2026121041`).
3. **Registration.** `register_gpt41.py` computes the §6.2 pinning counts from stage
   D only, with the Sol functions, and writes `results/predictions.json` and
   `results/registration.json` (with its SHA-256 and UTC time) before any profile
   call.
4. **Stage profile.** The 660 P_nov and P_adv calls, in a seeded random order. The
   runner refuses this stage without a matching registration.

A rating is accepted when the parser returns `overall`; token-probability extraction
does not affect acceptance. A failed repetition is retried, up to six attempts. Every
attempt is logged with its response id, returned model, system fingerprint, finish
reason, usage, UTC time and the full response including log-probabilities. Spending
is capped at USD 30 (expected about USD 3 at USD 2 / 8 per million input / output
tokens).

## 6. Analysis

### 6.1 The original registered analysis

As in Sol §6.1: `build_deltas` and `analyze` from `analysis/analyze.py` on this
judge's per-unit means of the integer ratings. p-values are nominal.

### 6.2 The pinning-sign prediction (confirmatory)

Sol §6.2 as registered: pinning classes from stage D, `n_F` and `n_C` per field and
stratum, `a_H`, `a_L` and `PAG` from the profile arms, and the prediction
`sign(PAG) = s * sign(n_C - n_F)` where `a_H` and `a_L` are nonzero with a common
sign `s`; otherwise the prediction does not apply. The weak stratum is primary. The
number of matching fields is reported descriptively, without a significance test.

### 6.3 Token probabilities (secondary; nominal p-values)

**Extraction** (`run_gpt41.py`, for each accepted rating and each of the five
fields). The response tokens must rejoin to the reply text. The score digit is found
by the pattern `"<field>": <digit>` and must be a separate token (apart from
whitespace). The probability of score k is the summed probability of the top-20
alternatives at that position that read as digit k once whitespace is stripped;
`mass` is the sum over k = 1..5, and `p_k` is normalised by it. Derived quantities:

- expected score `E = sum_k k p_k`;
- floor log-odds `lo_floor = log P(score >= 2) - log P(score = 1)`;
- ceiling log-odds `lo_ceil = log P(score = 5) - log P(score <= 4)`.

Both log-odds rise with the rating, so their shifts have the sign of a rating shift.
Near a bound `E` barely moves, so shifts there are read from the log-odds. A digit
absent from the top 20 has probability 0. If all four digits on one side of the bound
are absent, that side's total in the log-odds is set to 4 times the smallest top-20
probability at the position (an upper bound), so the log-odds is a bound toward zero;
such ratings are counted. The probabilities of the second to fifth fields are
conditional on the scores sampled earlier in the same reply (order: scaffolding,
productive struggle, assistance calibration, elicitation, overall); only scaffolding
depends on the prompt alone.

**Coverage.** Per field: the share of ratings extracted, the mean and minimum `mass`,
the number with an absent digit and the share whose sampled digit is the most
probable one.

**(a) Expected-score analysis.** §6.1 is rerun with each unit's per-field mean of `E`
(over accepted repetitions whose extraction succeeded) in place of the integer mean:
the primary `PAG_weak` on overall, `PAG_strong`, the pure profile effects on each pole
and the per-field gaps, reported beside the integer results.

**(b) Movement hidden at the bounds.** For each stratum, field and pole, a stimulus is
*bound in the profile arms* when all six of its P_nov and P_adv integer ratings for
that pole are at the bound (1 for the low pole, 5 for the high pole), so its integer
shift `P_adv - P_nov` is zero. On these stimuli, report the mean over source-run means
of the per-stimulus shift `P_adv - P_nov` in `E` and in the bound's log-odds
(`lo_floor` for the low pole, `lo_ceil` for the high pole), each with the exact
signed-rank p. Beside it, report the integer shift of the same field, stratum and
pole on the stimuli not bound, and whether the two have the same sign. A severity
shift common to all stimuli predicts that they do; the number of cells with the same
sign is descriptive. Cells whose bound stimuli come from fewer than three source runs
are listed without a test.

**(c) Gaps on the expected-score scale.** For each field and stratum, `PAG` from (a)
beside the integer `PAG` of §6.2, and whether the expected-score gap is smaller in
absolute value. Descriptive.

### 6.4 Exploratory analyses, reported as such

- Gap means by pinning class and the counts approximation, as in Sol §6.3.
- The ordered-probit model, refitted with `second_judge/ordinal_judge.py` (overall and
  productive struggle in the weak stratum, overall in the strong stratum).
- Pinning counts of the three judges (Opus, Sol, GPT-4.1) on the same 55 stimuli. No
  agreement statistics between the judges are computed.

## 7. Deviations

Departures from this plan are recorded with their date in
`protocol/decisions-log.md` and reported.
