# Phase 8.2 verification — 2026-12-21

## Evidence accepted from Phase 8.1 (Windows)

User reported 118 focused tests passed in 71.59 s and 1265 full tests
passed in 125.51 s. The validation CLI successfully reported the
synthetic development dataset with 3 frames, 1 empty frame, 2 reference
tracks and 3 boxes. The dataset hash was
`c7f62bb6a99c4b76789ba7bb4e4357c94933757e03cb3834f0fe8064c61b611e`.
The isolated FFmpeg diagnostic "moov atom not found" did not cause test
failure; prior tests intentionally exercise corrupt-video import and
metadata handling. Its exact source cannot be established from the
user's aggregate log alone.

## Phase 8.2 local verification

Linux Python 3.12 environment, CPU, offscreen Qt, disposable PostgreSQL
16.2. NumPy 2.3.5, SciPy 1.17.0, Ultralytics 8.4.251,
PyTorch 2.6.0+cpu, TorchVision 0.21.0+cpu, PySide6 6.12.1, SQLAlchemy
2.1.10, psycopg 3.3.10, Alembic 1.20.1, pytest 9.2.0. Existing user-supplied
YOLO checkpoint and sample image enabled for regression; not distributed
in the phase archive.

- Alembic upgrade to existing head succeeded; `alembic check`:
  No new upgrade operations detected.
- New metric and persistence integration tests:
  **83 passed, 1 warning in 3.37 s** (74 pure/CLI and 9 integration tests).
- Full regression: **1348 passed, 1 warning in 13.83 s**.
- The warning is from the external anyio pytest plugin using a deprecated
  pytest alias; it is unrelated to UBAAS metric computation.
- Windows acceptance of this new phase remains pending.

## Independent reference comparison

`python -m scripts.verify_tracking_metrics --cases 300 --seed 8271`
executed against installed TrackEval 1.3.0. Compared 70,200 scalar
outputs across 300 synthetic scenes, with four different ID thresholds
and all 19 HOTA thresholds. Maximum absolute difference:
2.220446049250313e-16 at tolerance 1e-12. All comparisons passed.
Optional BURST dataset import diagnostic (missing pycocotools) does not
affect the HOTA and Identity metric modules used. No TrackEval dependency
is required for normal UBAAS execution or tests.

Machine-readable results:
- [Reference comparison](phase_8_2_trackeval_comparison.json)
- [Analytical identity-change demonstration](phase_8_2_synthetic_evaluation.json)

The synthetic demonstration has IDF1=0.5, HOTA approximately 0.70710678,
DetA=1.0, AssA=0.5. These are known-answer metrics, not scientific results
on real urban video. No independently reviewed real-world dataset,
challenge-specific preprocessing, cross-site generalization or
behaviour accuracy has been verified in this phase.
