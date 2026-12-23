# Phase 12.8 — Behaviour annotation integration tests

## Scope and acceptance boundary

Phase 12.8 tests the behaviour annotation architecture introduced in 12.1–12.7.
It does not implement a new annotation engine, inferred behaviour recognition,
manual GUI, training dataset builder or scientific validation. New tests use
real PostgreSQL, synthetic research observations and caller-owned rollback.
They do not require YOLO/OSNet checkpoints or actual videos.

## Integration coverage

| Workflow | Cross-service acceptance evidence |
| --- | --- |
| Sequential, repeated, concurrent and point events | Track-derived subject, independent event IDs, automatic segment, half-open boundaries and explicit approvals |
| SOCIAL and GROUP | Independent shared events coexist with individual behaviour; member queries reflect correction and historical restoration |
| Exclusive groups | Pending peer warning, approved conflict blocking, unrelated subjects independent, correction and re-approval |
| Catalogue evolution | Historic ethogram and location preserved; restoration uses valid current definitions and location |
| Segment boundaries | Boundary point correctly associates, cross-window duration unassigned, invalid explicit reassociation rejected |
| Scope isolation | Reject foreign project/video and participant; stale revisions and failed edits leave journal/members unchanged |
| Legacy adoption | Prior approval recorded, explicit adoption resets to pending; only current approval opens the managed gate |
| Outer rollback | Event, member links and revision journal rolled back together; caller can continue afterwards |

Every workflow that writes history can check the actual deferred PostgreSQL
constraints. The tests compare the persisted before/after chain, version
sequence, current state, actor/reason metadata and timestamp. They use a fresh
project for each scenario and roll back all writes. PostgreSQL sequence
counters may advance even on rollback; use a dedicated test database, not
production or irreplaceable research data.

## Running acceptance

From the repository root with activated environment and a configured disposable
PostgreSQL database, apply existing migrations (12.7 revision 1270a1e00001):

```powershell
python -m alembic current
python -m alembic upgrade head
python -m alembic check
python -m pytest tests/test_behaviour_annotation_integration.py tests/test_behaviour_acceptance_verifier.py -q
python -m scripts.verify_behaviour_acceptance --output data/exports/phase_12_8_acceptance
python -m pytest tests/ -q -rs
```

The acceptance runner executes 20 explicit modules covering the domain,
ethogram, temporal contracts, multi-subject and operational evidence, segments,
managed revisions, legacy annotation and related database integrity. It requires
at least 418 collected tests and all eight end-to-end workflows; every required
module must appear and all executing tests must pass (no skip exceptions).
The fresh output directory contains:

- `junit.xml`: actual pytest results.
- `pytest.log`: captured stdout/stderr.
- `report.json`: counts, SHA-256, missing files/modules/workflows, failed/skipped
  cases, exit code and native diagnostic detection.

A nonzero subprocess exit, malformed/missing XML, mismatched counters,
unexpected skips, missing coverage or native fatal diagnostic fails the gate.
Use a *new* output directory for each run; the tool never overwrites evidence.
Its report is a local consistency check, not a cryptographic signature or proof
of exhaustiveness. The verifier's own synthetic evidence tests run separately
and as part of the full suite.

## Remaining boundaries

The new revision policy applies only to managed events. Old APIs may still
write unmanaged annotations; dataset preparation must explicitly enforce
managed current-approval and other quality gates. Training eligibility is an
approval prerequisite only. Track topology edits that would silently rewrite
managed records remain blocked. No user authentication/retention workflow,
multi-annotator reliability assessment, automatic behaviour recognition,
field-dataset benchmarking or GUI acceptance is claimed. Native Qt diagnostics
from earlier phases and trusted model verification are separate full-regression
concerns; the phase acceptance runner does not exercise Qt or model inference.

See [Phase 12.8 verification](verification/PHASE_12_8.md).
