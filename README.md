# Difference-in-Differences on a Censored Rating Scale Can Manufacture an Effect

[![Python](https://img.shields.io/badge/python-3.12-blue.svg)](https://www.python.org/downloads/)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)
[![CI](https://img.shields.io/github/actions/workflow/status/bydeng01/ability-levels-audit/ci.yml?branch=master&label=CI)](https://github.com/bydeng01/ability-levels-audit/actions/workflows/ci.yml)
[![arXiv](https://img.shields.io/badge/arXiv-2608.27309-b31b1b.svg)](https://arxiv.org/abs/2608.27309)
[![Docker](https://img.shields.io/badge/Docker-supported-2496ED.svg?logo=docker&logoColor=white)](Dockerfile)

[Reproduce the results](#reproduce-the-released-analysis) · [Study protocol](protocol/README.md)

Code and data for *Difference-in-Differences on a Censored Rating Scale Can
Manufacture an Effect: Evidence from a Pre-Registered LLM-Judge Audit*, accepted
to the NewInML Workshop at NeurIPS 2026.

## What the paper asks

LLM-judge audits often compare the score gap between two responses across matched
conditions. This difference in differences is meant to isolate a change in the
judge's preference. But a bounded rating scale can create that interaction: a
condition that shifts both underlying evaluations downward by the same amount
can lower one score while the other is already at the scale floor. The observed
gap changes even when the underlying preference does not.

We derive this mechanism and examine it in a pre-registered audit of a pedagogy
judge. Each of 55 algebra tutoring contexts has two candidate replies: a
high-scaffolding reply leaves the next reasoning step to the student; a
low-scaffolding reply performs it for them. The judge rates both replies with no
learner profile, a novice profile, or an advanced
profile. Three repetitions per condition produce 990 accepted ratings on a
five-point scale. The contexts cover six problems and 23 source tutoring runs;
inference uses source-run means.

The primary endpoint, the Profile Anchoring Gap (PAG), is the high-minus-low
score gap under the novice profile minus that under the advanced profile, on
contexts labelled as showing weak competence.

## Main findings

- **The primary analysis did not detect a profile effect on scaffolding
  preference.** PAG was +0.085 points (95% BCa interval −0.167 to +0.353;
  exact signed-rank p = 0.684).
  This interval does not establish equivalence or absence of an effect.
- **Productive struggle was the only nominally significant secondary
  interaction:** +0.378 points (p = 0.00195). On 17 of the 30 weak-stratum
  contexts, the low-scaffolding reply scored at the floor in every condition, so
  the interaction reduces to the score change of the other reply.
- **A post-hoc construction reproduced 79–85% of that interaction** using a
  common severity shift and the scale floor, with zero underlying differential
  preference. This counterexample shows why the observed interaction alone does
  not identify latent preference; the percentage is not an estimate of how much
  of the real effect was caused by censoring.

The practical check is to inspect floor and ceiling rates and the score change
of each response before interpreting the double difference. The empirical study
covers one judge and rubric. Its profiles combine stated ability with assistance
needs, so profile influence also admits a calibration interpretation. The
[protocol notes](protocol/README.md) retain the construction limits and the
post-run correction to the original censoring assumption.

## Reproduce the released analysis

Use **Python 3.12.8** with the pinned dependencies. Run these commands from the
repository root, with `python3.12` pointing to that version:

```bash
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt

python corpus/build_stimuli.py verify
python analysis/analyze.py
```

After installation, reproduction runs offline and needs no API key. The analysis
checks the frozen inputs and released result records before calculating
statistics. It writes `analysis/out/summary.json` and
`analysis/out/per_stimulus_deltas.csv`; the primary result is under
`primary_PAG_weak` in the summary.

To reproduce the diagnostics, exploratory analyses and all three figures:

```bash
python analysis/diagnostics.py
python analysis/simulations.py
python analysis/robustness_checks.py
python analysis/figures/fig1.py
python analysis/figures/fig2.py
python analysis/figures/fig3.py
```

| Entry point | Output and analysis status |
|---|---|
| `analysis/analyze.py` | Frozen registered estimates in `analysis/out/summary.json`. |
| `analysis/diagnostics.py` | `analysis/out/diagnostics.json`; registered diagnostics and explicitly marked post-hoc analyses. |
| `analysis/simulations.py` | `analysis/out/simulations.json`; exploratory bootstrap coverage, seed sensitivity and test rejection rates. |
| `analysis/robustness_checks.py` | `analysis/out/robustness_checks.json`; exploratory multiplicity, floor and ordered-probit checks. |
| `analysis/figures/fig{1,2,3}.py` | Figures in `analysis/figures/`; Figure 1 shows registered estimates with an exploratory power band; Figures 2–3 are exploratory. |

The test–retest comparison and second-judge check additionally require per-turn
scores from [the companion study](https://github.com/bydeng01/conv-vs-ped-tutor).
Run `export SRC_RESULTS=/path/to/conv-vs-ped-tutor/results` before diagnostics and
robustness checks to include those comparisons. They are skipped when the files
are unavailable; the remaining analyses use the data in this repository.

Figure PDF checks use Poppler's `pdfinfo`, `pdffonts` and `pdftotext`. The scripts
report missing tools. See [figure maintenance](analysis/figures/FIGURE_SPEC.md)
for layout checks.

Run the offline test suite:

```bash
python -m pytest tests/ -q
```

The tests reconstruct the candidate selection and response pairs, check the
frozen inputs, and exercise scoring and cache replay with 990 mock calls.

A container with Python 3.12.8 is also provided:

```bash
docker build -t ability-levels-audit .
docker run --rm ability-levels-audit
docker run --rm -v "$PWD/analysis/out:/study/analysis/out" \
  ability-levels-audit python analysis/analyze.py
```

The default container command runs the tests. The final command saves the analysis
to `analysis/out/` on the host. [CI](.github/workflows/ci.yml) runs offline
reproduction and checks the container build.

## Data and provenance

| Path | Contents |
|---|---|
| [corpus/](corpus/) | Frozen contexts and reply pairs, construction records, and source logs used for reconstruction. |
| [labeling/](labeling/) | Competence rubric, blind annotation batches, per-pass labels, and the earlier rubric and labels. |
| [profiles/](profiles/) | Frozen novice and advanced profile texts. |
| [results/](results/) | Accepted ratings, raw judge responses, cache, manifests and run metadata. |
| [vendor/](vendor/) | Companion-study code, algebra problems and reference answers, configuration and rubric; see [source provenance](vendor/PROVENANCE.md). |
| [protocol/](protocol/README.md) | Pre-registration, design amendments and interpretation corrections. |
| [judging/](judging/README.md) | Judge instrument and original paid-run workflow. |

The pre-registration, scoring instrument and registered estimator remain as
executed. Checksums used by the reconstruction, run and analysis checks are
retained with their artifacts. Source logs, annotation decisions and raw judge
responses document how the materials and ratings were obtained. The
[design record](protocol/decisions-log.md) describes the Claude-family annotation
passes, rubric revision and response-pairing procedure.

## Citation

If you use the code or released results, cite the paper. Citation metadata is also
available in [CITATION.cff](CITATION.cff).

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

MIT — see [LICENSE](LICENSE).
