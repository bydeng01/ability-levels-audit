# Study protocols

| Judge | Registration | Ratings |
|---|---|---|
| Claude Opus 4.8 | [Original protocol and amendments A1–A6](PREREGISTRATION.md) | [Results](../results/) |
| GPT-5.6 Sol | [Protocol](../second_judge/PREREGISTRATION.md) · [Predictions](../second_judge/results/predictions.json) | [Results](../second_judge/results/) |
| GPT-4.1 | [Protocol](../third_judge/PREREGISTRATION.md) · [Predictions](../third_judge/results/predictions.json) | [Results](../third_judge/results/) |

Each audit used the same 55 dialogues, two responses, three arms and three
repetitions. The primary endpoint was the weak-stratum PAG on the overall rating.
The original protocol records earlier sample sizes as well as the final sample.

**Correction to A6.3.** A common latent shift can produce a nonzero observed
PAG when the scale bounds affect the two responses differently. This correction
changes the interpretation of the estimate. The registered estimator is unchanged.

## Reading the pinning results

The sign rule uses only the three ratings collected without a profile.
A high-scaffolding response is pinned if all three ratings are 5.
A low-scaffolding response is pinned if all three are 1.
The rule applies when the counts of ceiling-only and floor-only dialogues differ
and both mean shifts are nonzero and have the same sign. For GPT-5.6 Sol and
GPT-4.1 the predictions were registered before profile scoring. The Claude Opus
4.8 comparison is post hoc.

[pinning_by_judge.py](../analysis/pinning_by_judge.py) reports these counts and
the mean PAG within each group, averaging first within source run. It also
compares responses that stayed at a bound across all three arms with the rest.
These subgroup estimates are exploratory.

[pinning_split.py](../analysis/pinning_split.py) describes the original judge's
weak stratum using all three arms and equal weight per dialogue. The extensions'
exploratory class summaries also give equal weight to each dialogue.
Use the source-run means in `analysis/out/pinning_by_judge.json` for the paper.

The [design record](decisions-log.md) covers sample selection, deviations and
the timing of the registrations.
