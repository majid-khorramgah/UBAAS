# Tracking Persistence and Integration Tests

Phase 7.7 stores **raw algorithm proposals**, not approved research
tracks, subject identities or behaviour events. Existing `tracks`,
`subjects`, detector results and annotation APIs remain unchanged.
A later researcher review can link a proposal to an approved research
track; no automatic assignment is performed here.

## Storage model

| Table | Responsibility |
|---|---|
| tracking_runs | One completed-source detector execution, independent tracker session token, backend/version, JSON configuration, frame step and run lifecycle |
| tracking_frames | One processed source frame per tracking run, even with no track observations |
| tracking_proposals | One algorithm ID scoped to a run, stable class metadata and latest lifecycle state |
| tracking_observations | Per-frame state, evidence association, geometry, visibility, confidence and optional state transition |

The authoritative source frame and detection ordinal are referenced,
not duplicated as images. Original frame index, timestamp, dimensions
and detector model are reconstructed from the saved DetectionFrame
and DetectionRun. Compound foreign keys prevent cross-run and
cross-frame associations; an associated ordinal references the raw
DetectionRecord in that frame. Repository validation also checks the
original class, exact detector score, model name, frame metadata,
image bounds and one-to-one evidence mapping.

Detection-associated, predicted and unobserved evidence retain their
domain semantics. Lost and removed observations from the current MOT
adapters remain unobserved, with no invented bounding box or detector
score. The generic schema also permits explicitly labelled predicted
observations under the existing domain contract, not fabricated
predictions.

Lifecycle transitions are stored on their corresponding observation with
an explicit flag and nullable previous state. The first state, every
change, reactivation and terminal removal can be reconstructed in
original timestamp order. No event is manufactured for an unchanged
state. A removed ID cannot reappear in its execution.

## Database migration

New revision: `77c0a1e00001` (parent `30b6c3d00101`).

The revision adds the four tables, indexes, constraints and a unique
key on existing DetectionFrame (id, run_id) required for a composite
foreign key. It neither drops nor rewrites existing data. The raw
evidence foreign keys are deferred until transaction commit, allowing
whole-source/project deletion to cascade cleanly while protecting an
individual referenced detection or frame from isolated deletion.
Application-level writes to completed detection runs remain prohibited.
Do not manually update/delete raw evidence or algorithm proposals through
SQL; the service is the supported mutation boundary.

Use the configured PostgreSQL database. Back up research data before
any migration, and run tests against a disposable/development database.

```powershell
python -m alembic current
python -m alembic upgrade head
python -m alembic check
python -m pytest tests/test_tracking_persistence.py -q
python -m pytest tests/ -q
```

Downgrading this revision on a disposable test database removes the
four new tables, including any stored tracking results; do not
downgrade a research database merely to test the migration.

## Replay persisted detection frames

The detection run must exist and be completed. Tracking is a separate
execution; rerunning the same source uses a new tracker session token.
Lifecycle reporting must be enabled; legacy confirmed-only results are
rejected rather than silently interpreted as complete lifecycle history.

```python
from src.database.connection import SessionLocal
from src.services import TrackingPersistenceService
from src.tracking import ByteTrackConfig, ByteTrackTracker

persistence = TrackingPersistenceService(SessionLocal)

# Use the ID of an existing completed DetectionRun and indices
# actually stored during that run.
summary = persistence.run_saved_frames(
    detection_run_id=existing_detection_run_id,
    tracker=ByteTrackTracker(ByteTrackConfig(emit_lifecycle=True)),
    frame_indices=range(first_frame, last_frame + 1),
    frame_step=1,
)

saved = persistence.get_result(summary.state.run_id, first_frame)
history = persistence.list_transitions(
    summary.state.run_id, tracker_id=1, limit=100,
)
```

Indices are explicit and sequential at the configured step; the
first index may be nonzero. Missing stored frames are errors, not
empty detector results. Recorded timestamps must strictly increase
and dimensions remain constant. Completion means the supplied
sequence completed, not that the whole video was covered.

For BoT-SORT fixed-camera mode use `BoTSortConfig(gmc_method="none",
emit_lifecycle=True)`. For sparse optical-flow GMC provide a
`frame_provider` callable accepting the stored DetectionResult and
returning a matching original FrameInput. Image loading/verification
is the caller's responsibility; the persistence service checks
matching metadata via TrackingService and never stores pixels. Use
only images from the associated recording. Image provenance is not
verified by a pixel checksum here.

The convenience method adopts and closes the tracker via
TrackingService, records actual backend version/configuration for
the supplied built-in tracker, processes one frame outside the database
transaction and commits one result at a time. It does not re-run the
detector or hold a database transaction during inference. A failed
or cancelled execution preserves its committed prefix; there is no
implicit retry or resume of tracker state.

## Lower-level persistence

`open_run` creates a running session using explicit source ID, session
token, tracker name, version, configuration and frame step.
`save_results` accepts a nonempty bounded batch (default 128), committing
all results or none. A single run row lock serializes concurrent writers;
a repository savepoint protects each frame within a caller transaction.
`complete_run`, `fail_run` and `cancel_run` are terminal. `managed_run`
finalizes normal completion, exceptions and cooperative cancellation.
It does not fabricate transitions on finalization. A lost/active
track at the end of the selected interval remains in its last observed
state, not automatically removed.

`get_result`, `get_summary` and paginated `list_transitions` return
immutable domain snapshots, not detached ORM objects. The summary's
algorithm track count is a count of local algorithm IDs, not people
or approved observations. Empty processed frames and absent frames
are distinct.

## Research and next phase

Persistence is groundwork for reproducible tracking comparison,
not an assertion of tracking accuracy or scientific validity.
GUI review, promotion to research Track/Subject, cross-video Re-ID,
trajectory editing, recovery of an interrupted model state and
coverage/accuracy benchmarking are later phases. No new dependency
or model asset is required by this phase.

Next: Phase 8 — Tracking Evaluation and Optimisation.


## Phase 8.1 — Independent tracking reference data

Reference preparation now checks completed persisted tracker outputs against
versioned, approved/exhaustive sequences with independent reference IDs,
original frame coverage and captured source SHA-256. The preparation
service is read-only and does not assign research identity or compute
metrics. See [Tracking Reference Datasets](TRACKING_REFERENCE_DATASETS.md)
for native JSON, curated MOT subset conversion, split checks and CLI.


## Phase 8.2 — Read-only tracking metrics

Completed run provenance and exact aligned frame coverage are reused by
TrackingEvaluationService. Reports retain the stored backend, run and
source detection details and dataset/reference hashes, without inserting
or updating any database records. See [Tracking Evaluation](TRACKING_EVALUATION.md).
No schema change or automatic research identity linkage.


## Phase 8.3 — Read-only continuity audit

TrackingContinuityService aligns a completed persisted run through
the same read-only reference service and exports timestamped switch
and recovery events plus per-reference/frame summaries. It does not
mutate raw tracking, database run status, approved Track/Subject IDs
or source videos. See [Tracking Continuity](TRACKING_CONTINUITY.md).
