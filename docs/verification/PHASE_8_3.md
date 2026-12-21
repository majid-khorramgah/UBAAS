# Phase 8.3 verification — 2026-12-21

## Phase 8.2 accepted on Windows

User reported 83 focused tests passed in 43.91 s and 1348 complete
tests passed in 114.78 s.

## Local verification

Linux Python 3.12 environment, CPU, offscreen Qt, disposable PostgreSQL
16.2. NumPy 2.3.5, SciPy 1.17.0, Ultralytics 8.4.251, PyTorch 2.6.0+cpu,
TorchVision 0.21.0+cpu, PySide6 6.12.1, SQLAlchemy 2.1.10,
psycopg 3.3.10, Alembic 1.20.1, pytest 9.2.0. Existing user-supplied
YOLO weights/sample image enabled for regression; not distributed.

- Phase 8.3 focused: **84 passed, 1 warning in 3.24 s** (75 pure/CLI and 9
  actual ByteTrack replay PostgreSQL integration tests).
- Full regression: **1432 passed, 1 warning in 15.97 s**.
- Alembic upgrade to existing head and check succeeded:
  No new upgrade operations detected.
- The warning is from the external anyio pytest plugin using a deprecated
  pytest alias; it is unrelated to UBAAS.
- Phase 8.2 numerical differential verification rerun: 300 scenes,
  70,200 scalar comparisons, maximum difference 2.220446049250313e-16.
  Its synthetic CLI demo output is byte-identical to the prior record.

## External reference comparison

`python -m scripts.verify_tracking_continuity --cases 300 --seed 8371`
against TrackEval CLEAR 1.3.0 produced 1,800 scalar comparisons, all passed
at tolerance 1e-12 (maximum absolute difference 2.220446049250313e-16).
Comparisons cover TP, FP, FN, IDSW, Frag and MOTA at four IoU thresholds
on synthetic sequences with continuous reference presence, nonempty
prediction sets in every sample, and no competing overlaps. This is a
restricted shared protocol, not complete TrackEval equivalence.
The primary tests independently validate UBAAS empty/absence gap and
coverage conventions. Optional BURST import diagnostic from TrackEval
(missing pycocotools) does not affect the CLEAR metrics module.

Machine-readable results:
- [Analytical six-frame continuity demo](phase_8_3_synthetic_continuity.json)
- [Restricted TrackEval comparison](phase_8_3_trackeval_comparison.json)

The demo: IDSW=2, fragmentation=1, absence-only recovery=1, TP=4,
FP=0, FN=1, MOTA-style=0.4. The example is not real-world accuracy.
No official challenge-specific preprocessing, external dataset review,
human behaviour accuracy, or real-world occlusion cause validation
is represented by these results. New phase Windows acceptance pending.
