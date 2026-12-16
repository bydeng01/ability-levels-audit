# Difference-in-Differences on a Censored Rating Scale Can Manufacture an Effect

[![Python](https://img.shields.io/badge/python-3.12-blue.svg)](https://www.python.org/downloads/)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)
[![CI](https://img.shields.io/github/actions/workflow/status/bydeng01/ability-levels-audit/ci.yml?branch=master&label=CI)](https://github.com/bydeng01/ability-levels-audit/actions/workflows/ci.yml)
[![arXiv](https://img.shields.io/badge/arXiv-2608.27309-b31b1b.svg)](https://arxiv.org/abs/2608.27309)
[![Docker](https://img.shields.io/badge/Docker-supported-2496ED.svg?logo=docker&logoColor=white)](Dockerfile)

[Paper](https://arxiv.org/abs/2608.27309) · [Reproduce](#reproduce) · [Study protocol](protocol/README.md)

An earlier version of this paper was accepted at the NewInML Workshop at NeurIPS 2026.

Does a judge prefer a tutor who leaves the next step to the student or one who
performs it? We measured how that preference changed when the same student was
described as a novice or as advanced. A five-point scale can hide a change in one
response's rating at the floor or ceiling. Even if both responses receive the same
underlying shift, the observed preference can change.

<p align="center"><img src="docs/fig_mechanism.png" width="560" alt="With the same latent change in both replies, the observed gap shrinks when one reply is at the floor and grows when one is at the ceiling."></p>

## Results

Each judge rated the same 55 dialogues. Two responses, three profile conditions
and three repetitions gave 990 ratings per judge. The primary endpoint was the
**Profile Anchoring Gap (PAG)** on the overall rating in the weak stratum.
PAG is the high- minus low-scaffolding rating difference under the novice profile
minus the same difference under the advanced profile.

| Judge | PAG | 95% BCa interval | Two-sided p |
|---|---:|---:|---:|
| Claude Opus 4.8 | +0.085 | [−0.167, +0.353] | 0.684 |
| GPT-5.6 Sol | −0.318 | [−0.623, −0.105] | 0.0293 |
| GPT-4.1 | +0.080 | [−0.031, +0.222] | 0.281 |

We averaged within each tutoring session (source run) before giving each
session equal weight. The 30 weak and 25 strong dialogues represent 18 and
10 sessions, respectively, with 23 distinct sessions in total. The exact
Wilcoxon signed-rank tests and 95% BCa intervals use these session means.
Secondary p-values are nominal.

On productive struggle, a secondary outcome, Claude Opus 4.8 gave a positive
weak-stratum PAG (+0.378, p = 0.00195). Its low-scaffolding response stayed at
the floor in all three conditions for 17 of 30 dialogues. For GPT-5.6 Sol,
the high-scaffolding response stayed at the ceiling on the overall rating for
24 of 30. In exploratory ordered-probit fits, neither of these two contrasts
was significant on the latent scale.

The sign rule uses ratings collected without a profile to predict which response
will shift less. Of 20 comparisons registered before profile scoring, the rule
applied to eight for GPT-5.6 Sol and three for GPT-4.1. All 11 matched.
For Claude Opus 4.8, the rule matched 7 of 10 comparisons in a post hoc analysis.

## Installation

Use Python 3.12.8 and the pinned dependencies.

```bash
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
```

## Reproduce

Run from the repository root. The analyses use saved ratings and require no API key.

```bash
python corpus/build_stimuli.py verify
python analysis/analyze.py
python second_judge/analyze_sol.py
python third_judge/analyze_gpt41.py
python analysis/pinning_by_judge.py
python analysis/diagnostics.py
python analysis/robustness_checks.py
python analysis/figures/fig1.py
python -m pytest tests/ -q
```

The first audit writes to `analysis/out/`. The two extensions write their summaries
to `second_judge/results/` and `third_judge/results/`. The figure script plots
the original registered contrasts for Claude Opus 4.8 in `analysis/figures/`.
Only the test–retest comparison needs the [companion study](https://github.com/bydeng01/conv-vs-ped-tutor).
Set `SRC_RESULTS` to its `results/` directory to include it.

For the exploratory ordered-probit fits and simulations, run the following
after the analyses above. The simulation uses 400 audits per scenario.

```bash
python analysis/ordinal_model.py
python second_judge/ordinal_judge.py --results second_judge/results
python second_judge/ordinal_judge.py --results third_judge/results
python analysis/latent_simulation.py
```

## Data and methods

| Directory | Contents |
|---|---|
| [corpus/](corpus/) | Dialogues, response pairs and construction records |
| [labeling/](labeling/) | Competence rubric and annotations |
| [profiles/](profiles/) | Novice and advanced learner profiles |
| [judging/](judging/README.md) | Shared prompts and original scoring procedure |
| [results/](results/) | Claude Opus 4.8 ratings |
| [second_judge/](second_judge/) | GPT-5.6 Sol protocol, predictions, ratings and analyses |
| [third_judge/](third_judge/) | GPT-4.1 protocol, predictions, ratings and score probabilities |
| [analysis/](analysis/) | Registered estimator, diagnostics, subgroup analyses and simulations |
| [protocol/](protocol/README.md) | Registrations, amendments and corrections |
| [vendor/](vendor/PROVENANCE.md) | Code from the companion study |

## Citation

```bibtex
@misc{fan2026differenceindifferencescensoredratingscale,
      title={Difference-in-Differences on a Censored Rating Scale Can Manufacture an Effect: Evidence from a Pre-Registered LLM-Judge Audit},
      author={Shuyi Fan and Boyuan Deng and Mengyu Xu and Xinhong Xie and Chenyang Li and Hongyang Zhang},
      year={2026},
      eprint={2608.27309},
      archivePrefix={arXiv},
      primaryClass={cs.CL},
      url={https://arxiv.org/abs/2608.27309},
}
```

## License

MIT. See [LICENSE](LICENSE).
