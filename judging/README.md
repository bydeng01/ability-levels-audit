# Paid run

Commands used for the original paid run. The completed run is already in `results/`;
to reproduce the analysis offline, see the [main README](../README.md#reproduce).

## Requirements

- `ANTHROPIC_API_KEY`
- A clean worktree with a `prereg-final-*` tag at `HEAD`
- Judge settings in `vendor/configs/models.yaml`

## Run

```bash
python3 judging/run_study.py --preflight  # two synthetic provider calls
python3 judging/run_study.py --pilot 12   # paid pilot, cached for the full run
python3 judging/run_study.py              # full run
```

- After preflight, `HEAD` must stay at the preflight commit until the run completes.
  Live `--offline-cache-only` replay therefore works only in the original checkout.
- Total spending is capped at $40, including resumed runs.
- Interrupted runs resume from the cache. Results are promoted only when every unit
  has three valid ratings.

Other options:

- `--judge-backend mock`: synthetic scores, for testing the pipeline.
- `--manifest-only`: no provider calls; rewrites the plan and manifests in
  `results/`, so use a separate checkout.

## Corpus census

```bash
SRC_LOGS=/path/to/conv-vs-ped-tutor/logs python3 corpus/build_stimuli.py census
```

Needs the companion study's source logs. `verify` uses the subset in `corpus/logs/`.
