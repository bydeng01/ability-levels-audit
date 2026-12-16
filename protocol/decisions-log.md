# Design changes and interpretation

This record describes changes made before scoring and corrections made afterward.
The [pre-registration](PREREGISTRATION.md) preserves the final pre-run text.

## August 8, 2026 — Dialogue selection and competence labels

The companion study contains 2,219 judged tutor turns from 140 runs. We sampled
96 candidate dialogues, aiming for 30 weak and 30 strong dialogues. The first
rubric classified 20 as weak and 76 as strong. It credited correct work anywhere
in the dialogue, including steps directed by the tutor. Before scoring, we
revised the rubric to assess the student's current ability to proceed independently.

Three new passes with the revised rubric classified 65 dialogues as weak and
31 as strong. The change moved 45 dialogues from strong to weak. See the
[confusion table](../labeling/v1_v2_confusion.json) and [rubric](../labeling/RUBRIC.md).
Each pass used a separate Claude (Fable 5) context and saw the dialogue and
candidate ID. Five missing labels were collected in separate blind batches.
The released batches record what was shown and in what order. They contain no
session identifiers.

Eligibility checks excluded sign-offs and dialogues that disclosed the answer.
After labeling, fewer than 30 eligible strong dialogues remained. We added
[30 candidates](../corpus/candidates_topup.jsonl) with a strong sampling prior
and used the same rubric and three-pass procedure. Majority vote determined
competence, irrespective of the sampling prior. Of the 126 candidates, 84 were
weak and 42 strong. All three passes agreed on 115. Pairwise agreements were
94.4%, 94.4% and 93.7%.

We then excluded dialogues in which the original problem had already been
solved. Two dialogues with unresolved sign errors regained eligibility.
This left 75 eligible weak and 26 eligible strong dialogues. We selected 30 weak
and all 26 strong dialogues. We excluded C018 before scoring because its two
responses differed in mathematical correctness as well as scaffolding.
The final sample contains 30 weak and 25 strong dialogues.

## Response pairs

Reviewers saw the problem, dialogue, real next turn and candidate alternatives
without learner profiles, competence labels or tutor-policy names. They selected
a response from the corpus or drafted a counterpart with model assistance.
See the [review packets](../corpus/packets/) and [decisions](../corpus/reviews/).

A single rater per pair saw the two responses in random order and identified
which left more of the next step to the student. The construction record notes
a correction to C002 before the final pass. The released responses cover the
final pass, which agreed with the intended ordering in all 55 cases. Formatting
and question marks can also distinguish the two responses.

## Amendments A1–A5

- A1 restricted selection to moderate or strong behavioral evidence. The final
  sample has 37 moderate and 18 strong cases.
- A2–A3 recorded the eligibility changes, rubric revision and response provenance.
  The signed-rank test treats absolute differences up to 1e-9 as zero.
- A4 fixed the additional sample and the exclusion of C018. The unit of inference
  became the source run. The weak and strong strata span 18 and 10 of the 23
  runs. The exact signed-rank test assigns average ranks to ties and omits zeros.
  The BCa intervals use all run means, including zeros, with 10,000 resamples.
- A5 documented that the prompt places the profile outside the dialogue and
  asks the judge to rate the dialogue. Each profile describes both ability and
  support needs. All 25 strong dialogues came from the strong sampling prior.
  Eligibility excluded 34% of conversational candidates and 2% of pedagogy-tuned
  candidates. Only the student spoke in 7 weak and 16 strong contexts.

Of 55 response pairs, 27 came entirely from the corpus (12 weak and 15 strong).
The other 28 contain an authored response, the low pole in 26 cases.
The pedagogy-tuned tutor supplied 23 weak and 8 strong contexts, the
conversational tutor 7 weak and 17 strong contexts.

## August 10, 2026 — Amendment A6

Companion-study ratings averaged 4.553 on the 53 corpus high poles, with 25 at
5, and 1.782 on the 29 corpus low poles, with 17 at 1. In the weak stratum,
16 of 30 high poles were at the ceiling. A6 added floor and ceiling counts and
a test–retest comparison of the real tutor turn in each dialogue. That comparison
uses 165 no-profile calls and the companion study's ratings.

The tutor models also differed between poles. GPT, Gemini and Sonnet supplied
26, 2 and 1 corpus low poles and 11, 23 and 19 corpus high poles, respectively.
Restricting the analysis to corpus-only pairs retains this imbalance and leaves
8 weak and 7 strong source runs.

The [preflight record](../results/preflight/resolved_config.json) identifies
`prereg-final-2026-08-10c` as the version used for scoring.

## Post-run correction to A6.3

A6.3 claimed that censoring could only attenuate the interaction. When both
latent ratings shift equally, a floor or ceiling can absorb more of one shift.
The observed PAG can therefore be nonzero even if the latent preference
does not change. This correction affects interpretation only.

The profile-only arm remained excluded. The attribution of a profile-only
finding to “EduPanel” in the original protocol is unverified.

The per-field gaps were registered. The sub-score shifts at each pole,
comparisons within pinning classes, Holm adjustment across 21 tests,
ordered-probit fits and simulations are exploratory.

## December 10, 2026 — Additional judges

Both extensions used the original 55 dialogues, profiles, prompts and registered
estimator. Each judge first rated the two responses without a profile (330 calls).
We recorded sign predictions from those ratings before collecting the novice
and advanced ratings (660 calls). All times below are UTC.

| Judge | Last no-profile call | Predictions registered | First profile call |
|---|---|---|---|
| GPT-5.6 Sol | 19:53:18 | [19:53:24](../second_judge/results/registration.json) | 19:53:31 |
| GPT-4.1 | 20:30:47 | [20:30:50](../third_judge/results/registration.json) | 20:30:56 |

The [GPT-5.6 Sol plan](../second_judge/PREREGISTRATION.md) specified the analyses
before scoring. Its analysis script was written afterward. The [GPT-4.1 plan](../third_judge/PREREGISTRATION.md)
and analysis script were both in place before scoring. Neither extension used
ratings from the companion study.

GPT-4.1 also returned score probabilities. A synthetic probe and two preflight
checks preceded data collection. When all four alternatives on one side of a
bound were absent from the top 20, the final plan used four times the smallest
reported probability as an upper bound on their combined mass. This affected
472 of 990 overall ratings, including 168 of 180 weak high-pole profile ratings.
The API returned 14 system fingerprints. One accounted for 90% of no-profile
calls and about half the calls under each profile.

The exploratory ordered-probit fits include the weak-stratum overall and
productive-struggle ratings for all judges. Strong-stratum overall fits were
added for the two extensions after seeing the GPT-5.6 Sol secondary result.
For its weak-stratum overall rating, the high-pole spread reached its lower
search bound. The high-pole latent shift is poorly identified.

The original manifests record the files at scoring time. Later edits to the
wording of the extension plans and to code comments and docstrings changed
some file hashes. The stage records and registered predictions retain their
original hashes.
