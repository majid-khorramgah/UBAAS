# Phase 10.7 Part 5 verification

Baseline: researcher-confirmed Phase 10.7 Part 4, 17 passed dedicated and 2682
passed full suite without skips or failures. Alembic check clean, head
1073a1e00001; README commit 00ef9c0.

## Local verification (2026-12-22)

Linux, Python 3.12.16, isolated real PostgreSQL, genuine local YOLO weights
available. The trusted OSNet source weights and SHA-256 from the researcher's
workstation were not present in this environment.

| Verification | Result |
| --- | --- |
| New unified revision suite | 29 passed in 3.34 s |
| Related revision/Track integration suites | 448 passed in 12.82 s |
| Full suite | 2710 passed, 1 skipped in 76.99 s |
| Alembic upgrade head (existing migrations) | Passed |
| Alembic check before and after suite | No new upgrade operations detected |

The existing opt-in skip was tests/test_reid_osnet_export.py:118 (set
UBAAS_OSNET_WEIGHTS and UBAAS_OSNET_WEIGHTS_SHA256 to verify a trusted pretrained
checkpoint). One existing AnyIO/Pytest deprecation warning was also reported.
No tests failed; no new tests skipped. No additional migration or requirements.

The unified tests exercise all five domains and eight journals, including
original and compensating operations, source/result topology membership,
keyset paging, domain and Track filters, cross-project/video scope, immutable
payloads, JSON export, malformed requests, stale tokens, preserved event labels,
topology conflict rejection and absence of fabricated legacy history.

## Reproduce on Windows

Extract the Part 5 patch into the existing accepted Part 4 working tree.

```powershell
python -m alembic current
python -m alembic check
python -m pytest tests/test_unified_revision_service.py -q
python -m pytest tests/test_unified_revision_service.py tests/test_track_lifecycle_topology_revision.py tests/test_track_assignment_revision_service.py tests/test_track_state_revision_service.py tests/test_revision_service.py tests/test_research_track_states.py tests/test_manual_bounding_box.py tests/test_track_split_merge.py tests/test_track_subject_assignment.py tests/test_research_track_lifecycle.py -q
python -m pytest tests/ -q -rs
```

Expected collection: 2711 tests. With all eight previously enabled genuine
checkpoint tests still configured and passing, 2711 passed and zero skips is
the target, not a result measured on Windows. The software acceptance does
not independently establish scientific validity on real urban footage.
