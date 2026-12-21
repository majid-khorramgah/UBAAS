# Track Lifecycle and Empty-Frame Handling

## Phase 7.6

Lifecycle reporting is available as an explicit opt-in for
ByteTrack and BoT-SORT:

```python
ByteTrackConfig(emit_lifecycle=True)
BoTSortConfig(emit_lifecycle=True)
```

The default confirmed-only behaviour remains unchanged.

## State semantics

| State | Evidence |
|---|---|
| Tentative | Current associated detector evidence; unconfirmed track |
| Tracked | Current associated detector evidence; confirmed track |
| Lost | No current associated detection |
| Removed | Terminal retirement from surviving backend pools |

Lost and removed observations have no bounding box, current
detection index, detection confidence or tracking confidence.
Missing evidence does not establish physical occlusion, departure,
absence from the observation area or identity.

Removal includes tracks pruned from the surviving backend pools.
It does not assert a particular real-world cause.

## Transitions

`TrackingResult.lifecycle_transitions` is:

- None: legacy confirmed-only mode.
- Empty tuple: lifecycle reporting enabled; no state changes.
- Nonempty tuple: actual state changes for the current result.

Each transition contains the local tracker ID, previous state and
current state. Session ID, frame index and original timestamp belong
to the parent TrackingResult.

A LOST-to-TRACKED transition is a proposed algorithm reactivation.
It is not researcher-confirmed person re-identification.

Retirement is emitted once. Reset clears the lifecycle state and
starts a new tracker session. History can be streamed by the caller;
this module does not retain every frame or persist database rows.

## Research and evidence integrity

No stale bounding box or fabricated prediction is emitted for
unobserved tracks. Independent tracking confidence and actual
visibility remain unknown where unsupported by evidence.

Persistence is planned for Phase 7.7. Tracking validation and
optimisation remain Phase 8. Appearance Re-ID remains Phase 9.

## Verification

Run the lifecycle tests and complete regression suite.
Record actual test results in the development log following execution.

```powershell
python -m pytest tests/test_track_lifecycle.py -q
python -m pytest tests/ -q
```

No new dependency or database migration is introduced.


## Phase 7.7 — Persistence integration

Completed detection runs now support independent raw tracker executions
through TrackingPersistenceService. Lifecycle-enabled TrackingResult
objects can be stored and reconstructed against their exact original
DetectionFrame and DetectionRecord evidence. Algorithm identities are
session local; existing research Track and Subject entities remain
separate. See [Tracking Persistence](TRACKING_PERSISTENCE.md) for
the schema, migration, transaction boundaries, replay API and verification.
