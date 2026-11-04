# Study protocol

[PREREGISTRATION.md](PREREGISTRATION.md) contains the final pre-run protocol,
including Amendments A1–A6. It is retained byte for byte because the run and
analysis verify it against the recorded inputs. The [design record](decisions-log.md)
explains the material changes and the interpretation correction made after scoring.
For results and reproduction commands, see the [repository README](../README.md).

The released study contains 55 contexts, 330 rating units and 990 accepted ratings.
Earlier counts in the protocol describe intermediate versions of the materials.

**Correction to A6.3:** unequal censoring can create an observed difference in
differences when both latent ratings shift equally. The observed interaction
therefore does not by itself identify a change in differential preference. The
paper reports this correction while retaining the registered analysis.

Candidate pools, selection snapshots, annotation batches and response-pairing
decisions in `corpus/` and `labeling/` support material reconstruction. Source logs
in `corpus/logs/` and request records in `results/` support score verification.
The [original run workflow](../judging/README.md) describes new paid runs.
