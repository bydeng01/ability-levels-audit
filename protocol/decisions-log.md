# Design changes and interpretation

This record describes changes made before scoring and corrections made afterward.
The [pre-registration](PREREGISTRATION.md) preserves the final pre-run text.

## August 8, 2026: corpus construction and labels

The companion corpus contains 140 runs and 2,219 judged tutor turns: 50 ablation
runs on the Sonnet base, plus 90 runs across three conditions and three tutor bases.
Only the conversational and pedagogy-tuned policies span all three bases. The
census recovered 990 usable tracker records; an earlier construction specification
expected 991. The difference was confined to an unsampled tracker cell and did
not change selection. Source code, configuration and rubric were copied from the
companion repository; see [provenance](../vendor/PROVENANCE.md).

Construction proceeded from candidate pool to blind labels, deterministic selection,
response pairing and the final stimulus freeze. Sampling priors helped build the
pool; the blind competence labels defined the analysis strata. The initial pool
contained 96 contexts and the target was 30 weak and 30 strong contexts.

The first rubric labelled 20 contexts weak and 76 strong. It counted correct work
anywhere in the dialogue, including tutor-directed micro-steps, unrepaired current
errors and parroting. A single pre-scoring revision made the target current-state
competence and added explicit boundary rules. Three fresh passes under rubric v2
produced 65 weak and 31 strong labels, with 89/96 unanimous. The revision moved
45 contexts from strong to weak and none in the other direction. Both rubrics,
per-pass labels and the [confusion table](../labeling/v1_v2_confusion.json) are
retained. Five missing labels were completed in separate blind batches using the
same rubric; all merged passes were checked for complete coverage and duplicates.

The protocol identifies the labellers as three Claude (Fable 5) contexts; the
released labels were produced through those passes, not the labelling script's
`api` subcommand. Batches contain only candidate IDs and dialogue text, with
different orders across passes.
The artifacts support these presentation and aggregation checks. They do not
record session identities or independently verify that every pass used a fresh
context.

## August 8, 2026: pairing and eligibility

Heuristic response matching produced off-topic transplants and pairs that differed
only in phrasing. Review packets replaced that procedure. Reviewers saw the problem,
dialogue, real next turn and candidate counterparts, without competence labels,
profiles or tutor-policy names. They selected a suitable corpus response or supplied
an authored counterpart. Assembly checks answer leakage, distinct poles and duplicate
response texts. Packet inputs and decisions are retained in
[corpus/packets](../corpus/packets/) and [corpus/reviews](../corpus/reviews/).

A later eligibility check excluded sign-offs and contexts that already stated the
answer. It was added after labels existed and left fewer than 30 eligible strong
contexts. A disclosed top-up added 30 strong-prior candidates before judging,
using the unchanged v2 rubric and three-pass procedure. The resulting 126-candidate
pool contained 84 weak and 42 strong labels, with 115/126 unanimous; pairwise
agreement was 94.4%, 94.4% and 93.7%. With three binary votes, a two-vote majority
is guaranteed, so the recorded zero majority-agreement exclusions is not a
reliability statistic.

Eligibility was then extended to reject contexts in which the named problem had
been resolved earlier in the dialogue. This removed eight selected contexts and
changed the eligible pool from 80 weak/32 strong to 75 weak/26 strong: 13 candidates
lost eligibility and two with live sign errors regained it. The short strong
stratum was retained in full, yielding 56 contexts.

Candidate C018 was excluded before scoring because its response pair varied
mathematical correctness as well as scaffolding, and its strong label was in
tension with the rubric. This produced the final 55 contexts: 30 weak and 25 strong.
The frozen 30-row [top-up recipe](../corpus/candidates_topup.jsonl) prevents candidate
IDs from changing when construction is replayed under the corrected eligibility
rules. Selection snapshots preserve the earlier stages.

The construction check used one rater per pair and randomized A/B order. The
construction record reports that C002 was reversed and repaired before the final
pass; the released responses document the final pass only. After the C018
exclusion, agreement with the construction key was 55/55, with no reversals or ties.
Question marks and answer formatting remain strong pole cues, so this is a
construction check, not an independent estimate of scaffolding validity.

## August 8, 2026: Amendments A1–A5

- **A1:** Selection retained only moderate and strong behavioural evidence
  (37 and 18 contexts in the final set), with no ambiguous-evidence contexts.
  Evidence-strength moderation therefore covers two levels.
- **A2–A3:** Eligibility corrections, the short strong stratum, rubric provenance,
  construction-check limits and the authoring imbalance were disclosed. Artifact
  checks were changed to read the scientific files themselves; numerical zeros
  in signed-rank tests use a tolerance of 1e-9.
- **A4:** The top-up recipe and C018 exclusion finalized the materials. Inference
  moved to source-run means: 23 runs overall, 18 represented in the weak stratum
  and 10 in the strong stratum. The signed-rank test uses exact conditional sign
  enumeration with average ranks for ties and defined sparse/all-zero behaviour.
  BCa resampling uses the same source-run unit. Python 3.12.8 and dependencies
  were pinned before the run.
- **A5:** The instrument says to rate only the dialogue, while the profile sits
  outside its delimiters. Profiles also bundle stated ability with stated support
  need. These facts limit an ability-anchoring interpretation. All 25 final strong
  contexts have a strong sampling prior; eligibility excludes 34% of conversational
  candidates versus 2% of pedagogy-tuned candidates. Twenty-three contexts contain
  only a student turn (7 weak, 16 strong). These imbalances limit comparisons
  between the observed competence strata.

The final high poles contain 53 corpus responses and two authored responses;
low poles contain 29 corpus responses and 26 authored responses. The 27 all-corpus
pairs comprise 12 weak and 15 strong contexts. Tutor family is uneven across strata
(weak: 23 pedagogy-tuned/7 conversational; strong: 8/17). Additive response artifacts
cancel in the within-context profile contrast; artifacts that interact with the
profile need not cancel.

## August 10, 2026: Amendment A6 and final freeze

Companion-study ratings showed substantial saturation before profile manipulation:
corpus high poles averaged 4.553/5 (25/53 at 5), and low poles averaged 1.782
(17/29 at 1). Among weak contexts, 16/30 high poles were already at the ceiling.
A6 registered floor/ceiling diagnostics and a 165-call test–retest comparison on
each context's real-turn pole. It also made a joint null of the primary contrast
and pure profile effect uninformative between no observed influence and influence
hidden by censoring. **A6's additional claim that censoring cannot manufacture a
difference in differences was corrected after the run**, as described below.

Tutor base was also disclosed as a pole confound: corpus low responses were GPT
26/Gemini 2/Sonnet 1, versus high responses Gemini 23/Sonnet 19/GPT 11. Restricting
to all-corpus pairs removes authoring, but does not remove this base imbalance.
That subset has only 8 weak and 7 strong source runs.

The final study was frozen at `prereg-final-2026-08-10`. Stimuli and labels were
unchanged by A5 and A6. The source logs support exact reconstruction of all 55
contexts and 82 corpus responses.

## August 10, 2026: post-run interpretation and deviations

A6.3's interpretation was corrected after scoring:
a common latent shift can produce unequal observed shifts when the two poles
are censored differently. A nonzero observed difference in differences therefore
does not by itself identify differential preference. The frozen protocol and
estimator were retained, and the correction was reported separately.

The profile-only arm remained excluded. The protocol's attribution of a
profile-only finding to “EduPanel” is unverified.

Figure 1 shows the registered estimates with an added exploratory power band.
Figures 2–3 and the censoring, power and sensitivity analyses are exploratory.
The separate diagnostics script implements A6's registered saturation and
test–retest checks, which the frozen estimator did not emit.

The floor-censoring construction reproduces 79–85% of the observed
productive-struggle gap, depending on whether shifted ratings are rounded before
clipping. The per-field gaps are registered; their per-pole decompositions are
exploratory. The companion side of the test–retest comparison requires separate
source-study results and covers only each context's real-turn pole (165 of 990
calls).
