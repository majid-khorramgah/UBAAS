# Phase 11.1 — Trajectory Data Models

## Purpose

Represent a research Track's movement as sparse, frame-addressable image points without modifying raw detections, tracking proposals/observations, Re-ID decisions, or behavioural events. This phase establishes the schema, value object, scoped read queries, source validation and Track evidence guards. No automatic extraction, point creation/editing service, user interface or scientific movement measurement is introduced yet.

## Ownership and units

```text
Project 1 ── N Video 1 ── N Track 1 ── 0..1 Trajectory 1 ── N TrajectoryPoint
                              │
                              └── optional current Subject
```

- A Track has at most one trajectory; a trajectory may contain no points. No rows are backfilled for existing Tracks.
- Video and current Subject are resolved from the owning Track. No independent Subject or video fields are stored on a trajectory, so attaching, reassigning or detaching a Subject does not silently rewrite trajectory data or create an independent identity.
- Coordinates are continuous original image pixel edge coordinates, origin top-left, x increasing rightwards, y increasing downwards. Valid coordinates are within [0,width] and [0,height], consistent with research XYXY boxes. They are neither metres nor GPS/world coordinates.
- Frame index is zero-based. Timestamp is nominal CFR frame_number / fps, in seconds from video start, strictly before video duration and within the inclusive Track interval. Source video must have finite positive fps, duration and positive integer dimensions. Variable-frame-rate timestamp ingestion and calibration are not implemented here.

## Tables

| Table | Fields |
| --- | --- |
| trajectories | id, track_id (unique), coordinate_system=image_pixel, revision, created_at, updated_at |
| trajectory_points | id, trajectory_id, frame_number, timestamp, x, y, source, observation_id, box_revision_id, confidence, is_active, revision, created_at, updated_at |

The unique key (trajectory_id, frame_number) reserves the frame even for an inactive point. Points can be sparse; absence is not evidence that a pedestrian is absent or stationary. ORM reads order points by frame. Use repository keyset pagination rather than loading all points for large videos. Positive revision counters default to 1; inactive status and revisions are foundations for later services, not an implemented undo/redo journal or authorization mechanism.

## Point evidence

| Source | Required evidence | Confidence |
| --- | --- | --- |
| manual | no inference/box reference | NULL |
| tracking_observation | FK to the original tracking observation | optional [0,1] |
| research_box | FK to an active historical bounding-box revision | NULL |

Point source is independent of researcher identity approval. A tracker observation can be checked for matching video, frame, timestamp and presence of geometry; the observation is not automatically equivalent to a research Track. The box revision must belong to the same research Track and frame, with matching box timestamp and active revision state; it remains a historical record if subsequently corrected. Source coordinates are not automatically computed or compared to a box centre in this phase. Evidence FKs defer checks until commit and block deleting a referenced source by itself. Whole-project/video removal follows existing cascading project/Track ownership rules; do not treat these tables as an immutable archival store. Cross-scope source links, pixel upper bounds and frame timing require the repository validation before persistence; SQL constraints alone only enforce local values, keys and reference existence.

## Reusable value and read APIs

```python
from src.trajectory import TrajectoryPointData
from src.database.connection import SessionLocal
from src.database.repositories import TrajectoryRepository

point = TrajectoryPointData(
    frame_number=25, timestamp=1.0, x=100.0, y=80.0, source="manual"
)
point.validate_in_video(fps=25.0, width=1920, height=1080,
                        duration=12.0, track_start=0.0, track_end=10.0)

# Replace IDs with actual project/video/Track IDs.
with SessionLocal.begin() as session:
    repo = TrajectoryRepository(session)
    trajectory = repo.get_for_track(1, 1, 1)
    points = repo.list_points(1, 1, 1, after_frame=-1, limit=500)
    # repo.validate_point(1, 1, 1, point) validates actual metadata and evidence.
```

The immutable value object rejects booleans, invalid numbers, NaN, infinity, inconsistent provenance, out-of-bounds coordinates and nominal timing mismatch. The scoped repository returns no data for a nonmatching project/video/Track; inactive points are omitted by default. Page limit is 1–10,000. It exposes no insert/update/delete command. When a later writer is added it must lock the owning Track first, require explicit researcher review where appropriate, validate source/video/frame scope and maintain revision/provenance history. Do not write ORM rows directly in production; tests use synthetic fixtures to verify schema constraints.

## Integration with Track management

- Legacy hard delete rejects Tracks with a trajectory, even if empty.
- Track interval changes and lifecycle compensations cannot exclude any stored trajectory point (including inactive ones).
- Undoing Track creation is blocked when a trajectory exists.
- Split/merge and topology compensation are blocked for participants with a trajectory until an explicit, reviewed point transfer protocol exists.
- Archive and Subject assignment/detachment retain trajectory data.
- The Phase 10.8 audit remains scoped to its earlier research domains; an integrated trajectory audit is future work.

## Migration and limits

Additive revision **1110a1e00001**, predecessor 1073a1e00001. Back up important data first, then run `python -m alembic upgrade head` and `python -m alembic check`. No dependencies or checkpoints changed. Empty schema downgrade is supported; populated downgrade is deliberately refused to prevent silent loss. No direction, centre-point computation, interpolation, entry/exit, edit/recovery or real-world speed/distance calculation is implemented here. Next: Phase 11.2 — Centre-point and direction calculation.
