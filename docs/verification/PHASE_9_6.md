

## Phase 9.6 — Local trajectory continuity proposals (Part 1)

Adds immutable endpoint evidence and pending-only proposals for distinct tracks within one video and tracking session. Requires strictly increasing frame and time, caller-supplied positive time and pixel-distance limits, and actual first/last observations in a shared fixed-camera coordinate system. No appearance matching, identity assignment, automatic merging, persistence or review workflow. Thresholds require local calibration. This is a pairwise primitive, not a batch candidate generator.

Verification: 14 dedicated synthetic tests passed in the Linux environment. Full Windows regression remains pending. No dependency or schema changes.

## Phase 9.6 Part 2 — Batch continuity verification

Windows researcher confirmation for Part 1: 14 dedicated tests, 50 shared
candidate/gallery/matching tests and 1665 full-suite tests passed. Part 2 was
built on the exact uploaded full 9.5 archive plus the 9.6 Part 1 archive.

Local Linux Python 3.12, PyTorch 2.16.0+cpu, torchvision 0.29.2+cpu, isolated
PostgreSQL, with actual local YOLO checkpoint and sample enabled:

- 37 new batch tests passed in 0.48 seconds (one unrelated AnyIO pytest
  deprecation warning).
- 87 combined candidate, gallery and matching tests passed in 0.53 seconds.
- 170 Re-ID tests passed, one optional pretrained OSNet test skipped,
  in 12.20 seconds.
- Full suite: 1701 passed, one optional pretrained OSNet test skipped,
  one warning, in 28.45 seconds.
- Alembic check: no new upgrade operations detected.
- Expected Windows total with the same enabled optional tests as the preceding
  user run: 1702 passed. Expected combined Re-ID total: 171 passed. Windows
  verification for this part remains pending.

The synthetic batch report `phase_9_6_batch_candidates.json` records the
input spans, policy, measured gaps/distances, ranking and diagnostics.
A seeded synthetic test verifies the time-window algorithm against a brute
force reference. Other tests cover duplicates, sorting ties, scope, exact
threshold boundaries, missing/overlapping intervals, budget failure, output
truncation and collection from real TrackingResult contracts. These are
engineering checks; no urban trajectory accuracy or identity inference
performance is claimed. No real pedestrian footage or subject data included.
