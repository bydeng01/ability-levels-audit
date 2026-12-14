# Difference-in-Differences on a Censored Rating Scale Can Manufacture an Effect

[![Python](https://img.shields.io/badge/python-3.12-blue.svg)](https://www.python.org/downloads/)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)
[![CI](https://img.shields.io/github/actions/workflow/status/bydeng01/ability-levels-audit/ci.yml?branch=master&label=CI)](https://github.com/bydeng01/ability-levels-audit/actions/workflows/ci.yml)
[![arXiv](https://img.shields.io/badge/arXiv-2608.27309-b31b1b.svg)](https://arxiv.org/abs/2608.27309)
[![Docker](https://img.shields.io/badge/Docker-supported-2496ED.svg?logo=docker&logoColor=white)](Dockerfile)

[Paper](https://arxiv.org/abs/2608.27309) · [Reproduce](#reproduce) · [Study protocol](protocol/README.md)

Code and data for *Difference-in-Differences on a Censored Rating Scale Can
Manufacture an Effect: Evidence from a Pre-Registered LLM-Judge Audit* (NewInML
Workshop at NeurIPS 2026).

On a bounded rating scale, a difference in differences can change even when the
underlying preference does not. The paper shows this in a pre-registered audit of an
LLM pedagogy judge: does a learner profile (novice or advanced) in the prompt change
the judge's preference between a tutor reply that leaves the next step to the
student and one that performs it?

Main results:

- **Primary endpoint:** no detectable profile effect.
- **Productive struggle:** the only nominally significant sub-score effect. In more
  than half of the weak-competence contexts, one reply is at the scale floor in every
  condition.
- **Censoring:** a construction with no differential preference reproduces most of
  that effect.

<p align="center"><img src="docs/fig_mechanism.png" width="560" alt="With the same latent change in both replies, the observed gap shrinks when one reply is at the floor and grows when one is at the ceiling."></p>

## Installation

Python 3.12.8:

```bash
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
```

## Reproduce

Runs offline; no API key needed.

```bash
python corpus/build_stimuli.py verify   # rebuild the stimuli
python analysis/analyze.py              # registered analysis
python analysis/diagnostics.py          # registered diagnostics and post-hoc analyses
python analysis/simulations.py          # post-hoc
python analysis/robustness_checks.py    # post-hoc
python analysis/figures/fig1.py         # figures
python analysis/figures/fig2.py
python analysis/figures/fig3.py
python -m pytest tests/ -q              # tests
```

Outputs go to `analysis/out/`. Two comparisons need the
[companion study](https://github.com/bydeng01/conv-vs-ped-tutor)'s results: set
`SRC_RESULTS=/path/to/conv-vs-ped-tutor/results`. A [Dockerfile](Dockerfile) with the
same environment is included.

## Repository

| Path | Contents |
|---|---|
| [corpus/](corpus/) | Stimuli and how they were built |
| [labeling/](labeling/) | Competence labels |
| [profiles/](profiles/) | Novice and advanced profile texts |
| [judging/](judging/README.md) | Judge prompts and the paid-run workflow |
| [results/](results/) | Judge ratings and run records |
| [analysis/](analysis/) | Analysis and figure scripts |
| [protocol/](protocol/README.md) | Pre-registration and design record |
| [vendor/](vendor/PROVENANCE.md) | Code copied from the companion study |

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
