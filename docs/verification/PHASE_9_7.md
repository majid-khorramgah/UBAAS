# Phase 9.7 — Review workflow verification

The researcher confirmed Phase 9.6 Part 2 on Windows: 37 dedicated,
87 combined, and 1702 full-suite tests passed.

Built on the exact uploaded 9.5 full archive and both delivered 9.6
revision archives. Local Linux CPU Python 3.12 / PyTorch 2.16.0+cpu /
torchvision 0.29.2+cpu, isolated PostgreSQL, with the actual local
YOLO checkpoint/sample enabled:

| Suite | Observed result |
| --- | --- |
| Review (new) | 51 passed in 0.74 s |
| Review + Candidates + Candidate Batch | 102 passed in 0.71 s |
| All Re-ID | 221 passed, 1 skipped in 12.34 s |
| Full project | 1752 passed, 1 skipped in 30.13 s |
| Alembic check | No new upgrade operations detected |

One unrelated AnyIO pytest deprecation warning in each run. The optional
pretrained OSNet checkpoint test was skipped in this environment. With both
previous optional checkpoint tests enabled as in the user's Windows run,
the expected full-suite count is 1753 passed and all-Re-ID count 222.
Windows confirmation for this milestone is pending.

51 new dedicated tests exercise explicit decisions, required reviewer
and rationale, UTC timestamp normalization and audit ordering, invalid
inputs and transitions, stale revisions, reopening/correction, competing
approvals, immutable history snapshots, capacity, filtering, summaries,
batch integrity and truncated batches. The synthetic JSON report contains
two generated proposals and four simulated review events, including a
reopened and corrected decision. It is not real researcher decisions or
identity-labelled pedestrian data.

No model, media, dependency, schema or track/subject mutation. Review state
and history remain in memory; authorization, persistence, transactional
concurrency, GUI and validation on real researcher-reviewed data are pending.
