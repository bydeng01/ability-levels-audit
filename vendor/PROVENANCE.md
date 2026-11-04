# Companion-study source

The code, model configuration, algebra problems and rubric in `vendor/` were
copied from [conv-vs-ped-tutor](https://github.com/bydeng01/conv-vs-ped-tutor),
commit `ab5ea2a99d67cc2b23808c52e841301c5e56d887` on `main`, on August 8, 2026.
The source worktree was clean, and the copies were checked against the source.

The package layout is preserved so imports and relative data paths work
unchanged. The audit reuses these files verbatim; its study-specific code lives
in `corpus/`, `labeling/`, `judging/` and `analysis/`. The frozen run records
verify the instrument, model configuration and rubric used for scoring.

## Copied files

- `analysis/__init__.py`
- `analysis/metrics.py`
- `analysis/judge.py`
- `analysis/judge_pedagogy.py`
- `agents/__init__.py`
- `agents/config.py`
- `agents/state.py`
- `agents/logging_utils.py`
- `agents/model_client.py`
- `agents/extraction.py`
- `agents/cold_baseline.py`
- `protocol/__init__.py`
- `protocol/leakage.py`
- `protocol/session.py`
- `domain/__init__.py`
- `domain/algebra/__init__.py`
- `domain/algebra/checker.py`
- `domain/algebra/problems.yaml`
- `configs/models.yaml`
- `supplement/judge_pedagogy_rubric.md`
